#include "packfile.h"

#include <algorithm>
#include <cstring>

namespace tesruntime {

namespace {

constexpr std::uint32_t kNone = 0xFFFFFFFFu;
constexpr std::uint32_t kHeaderSize = 0x40;
constexpr std::uint32_t kSectionHeaderSize = 0x30;
constexpr std::uint32_t kDataSection = 2;
constexpr std::uint32_t kDontDeallocate = 0x80000000u;
constexpr const char* kRootClass = "hkRootLevelContainer";

std::uint32_t U32(const std::string& s, std::size_t at) {
    std::uint32_t v;
    std::memcpy(&v, s.data() + at, 4);
    return v;
}

void Put32(std::string& s, std::uint32_t v) { s.append(reinterpret_cast<const char*>(&v), 4); }

void PadTo16(std::string& s, char fill) {
    while (s.size() % 16) s.push_back(fill);
}

void SectionHeader(std::string& out, const char* tag, std::uint32_t start, const std::uint32_t (&offs)[6]) {
    char name[20];
    std::memset(name, 0, sizeof(name));
    std::memcpy(name, tag, std::min<std::size_t>(std::strlen(tag), 19));
    name[19] = static_cast<char>(0xFF);
    out.append(name, 20);
    Put32(out, start);
    for (std::uint32_t o : offs) Put32(out, o);
}

}  // namespace

bool Packfile::Parse(const std::string& b, std::string* err) {
    auto fail = [&](const char* why) { if (err) *err = why; return false; };
    if (b.size() < kHeaderSize + 3 * kSectionHeaderSize) return fail("too short");
    if (U32(b, 0) != 0x57E0E057u || U32(b, 4) != 0x10C0C010u) return fail("not a packfile");
    if (b[0x10] != 8 || b[0x11] != 1) return fail("not a little-endian 64-bit packfile");
    if (U32(b, 0x14) != 3) return fail("section count is not 3");
    header_ = b.substr(0, kHeaderSize);
    std::uint32_t sec[3][7];
    for (int i = 0; i < 3; ++i)
        for (int k = 0; k < 7; ++k) sec[i][k] = U32(b, kHeaderSize + i * kSectionHeaderSize + 0x14 + k * 4);
    if (sec[2][0] + sec[2][3] > b.size() || sec[0][0] + sec[0][1] > b.size()) return fail("truncated");

    std::map<std::uint32_t, std::string> nameAt;
    const std::uint32_t cn = sec[0][0];
    for (std::uint32_t p = 0; p + 5 < sec[0][1] && b[cn + p + 4] == '	';) {
        const std::uint32_t sig = U32(b, cn + p);
        const std::string name(b.c_str() + cn + p + 5);
        nameAt[p + 5] = name;
        classes_.emplace_back(sig, name);
        p += 5 + static_cast<std::uint32_t>(name.size()) + 1;
    }

    const std::uint32_t ds = sec[2][0];
    data_.assign(b.begin() + ds, b.begin() + ds + sec[2][1]);
    for (std::uint32_t p = sec[2][1]; p + 8 <= sec[2][2]; p += 8) {
        const std::uint32_t src = U32(b, ds + p);
        if (src != kNone) local_[src] = U32(b, ds + p + 4);
    }
    for (std::uint32_t p = sec[2][2]; p + 12 <= sec[2][3]; p += 12) {
        const std::uint32_t src = U32(b, ds + p);
        if (src != kNone) global_[src] = {U32(b, ds + p + 4), U32(b, ds + p + 8)};
    }
    for (std::uint32_t p = sec[2][3]; p + 12 <= sec[2][4]; p += 12) {
        const std::uint32_t src = U32(b, ds + p);
        if (src == kNone) continue;
        auto it = nameAt.find(U32(b, ds + p + 8));
        if (it == nameAt.end()) return fail("virtual fixup names no class");
        objects_[src] = it->second;
    }
    return true;
}

std::string Packfile::Write() const {
    std::string names;
    std::uint32_t rootName = 0;
    std::map<std::string, std::uint32_t> nameOff;
    for (const auto& [sig, name] : classes_) {
        Put32(names, sig);
        names.push_back('\t');
        nameOff[name] = static_cast<std::uint32_t>(names.size());
        if (name == kRootClass) rootName = static_cast<std::uint32_t>(names.size());
        names.append(name);
        names.push_back('\0');
    }
    PadTo16(names, static_cast<char>(0xFF));

    std::string data(data_.begin(), data_.end());
    PadTo16(data, '\0');
    const std::uint32_t localAt = static_cast<std::uint32_t>(data.size());
    for (const auto& [src, dst] : local_) { Put32(data, src); Put32(data, dst); }
    PadTo16(data, static_cast<char>(0xFF));
    const std::uint32_t globalAt = static_cast<std::uint32_t>(data.size());
    for (const auto& [src, g] : global_) { Put32(data, src); Put32(data, g.section); Put32(data, g.dst); }
    PadTo16(data, static_cast<char>(0xFF));
    const std::uint32_t virtualAt = static_cast<std::uint32_t>(data.size());
    for (const auto& [src, name] : objects_) { Put32(data, src); Put32(data, 0); Put32(data, nameOff.at(name)); }
    PadTo16(data, static_cast<char>(0xFF));
    const std::uint32_t end = static_cast<std::uint32_t>(data.size());

    std::string out = header_;
    std::memcpy(&out[0x24], &rootName, 4);
    const std::uint32_t cnStart = kHeaderSize + 3 * kSectionHeaderSize;
    const std::uint32_t cnSize = static_cast<std::uint32_t>(names.size());
    const std::uint32_t dataStart = cnStart + cnSize;
    SectionHeader(out, "__classnames__", cnStart, {cnSize, cnSize, cnSize, cnSize, cnSize, cnSize});
    SectionHeader(out, "__types__", dataStart, {0, 0, 0, 0, 0, 0});
    SectionHeader(out, "__data__", dataStart, {localAt, globalAt, virtualAt, end, end, end});
    out += names;
    out += data;
    return out;
}

std::int32_t Packfile::I32(std::uint32_t at) const {
    std::int32_t v;
    std::memcpy(&v, data_.data() + at, 4);
    return v;
}

std::int16_t Packfile::I16(std::uint32_t at) const {
    std::int16_t v;
    std::memcpy(&v, data_.data() + at, 2);
    return v;
}

std::uint32_t Packfile::Pointer(std::uint32_t at) const {
    auto it = global_.find(at);
    return it == global_.end() || it->second.section != kDataSection ? kNone : it->second.dst;
}

std::string Packfile::String(std::uint32_t at) const {
    auto it = local_.find(at);
    if (it == local_.end() || it->second >= data_.size()) return {};
    const char* p = reinterpret_cast<const char*>(data_.data() + it->second);
    return std::string(p, strnlen(p, data_.size() - it->second));
}

std::uint32_t Packfile::ArrayData(std::uint32_t at) const {
    auto it = local_.find(at);
    return it == local_.end() ? kNone : it->second;
}

const HkClass* Packfile::ClassAt(std::uint32_t obj) const {
    auto it = objects_.find(obj);
    return it == objects_.end() ? nullptr : FindHkClass(it->second);
}

std::uint32_t Packfile::MemberAt(std::uint32_t obj, const char* member) const {
    const HkMember* m = FindHkMember(ClassAt(obj), member);
    return m ? obj + m->offset : kNone;
}

std::vector<std::uint32_t> Packfile::OfClass(const std::string& cls) const {
    std::vector<std::uint32_t> out;
    for (const auto& [off, name] : objects_)
        if (name == cls) out.push_back(off);
    return out;
}

void Packfile::SetI32(std::uint32_t at, std::int32_t v) { std::memcpy(data_.data() + at, &v, 4); }
void Packfile::SetI16(std::uint32_t at, std::int16_t v) { std::memcpy(data_.data() + at, &v, 2); }
void Packfile::SetF32(std::uint32_t at, float v) { std::memcpy(data_.data() + at, &v, 4); }

void Packfile::SetPointer(std::uint32_t at, std::uint32_t target) {
    std::memset(data_.data() + at, 0, 8);
    local_.erase(at);
    if (target == kNone) global_.erase(at);
    else global_[at] = {kDataSection, target};
}

void Packfile::SetString(std::uint32_t at, const std::string& s) {
    const std::uint32_t off = Append(static_cast<std::uint32_t>(s.size()) + 1);
    std::memcpy(data_.data() + off, s.data(), s.size());
    std::memset(data_.data() + at, 0, 8);
    global_.erase(at);
    local_[at] = off;
}

std::uint32_t Packfile::Append(std::uint32_t n) {
    while (data_.size() % 16) data_.push_back(0);
    const std::uint32_t off = static_cast<std::uint32_t>(data_.size());
    data_.resize(data_.size() + n, 0);
    return off;
}

void Packfile::RegisterClass(const std::string& name, std::uint32_t signature) {
    for (const auto& c : classes_)
        if (c.second == name) return;
    classes_.emplace_back(signature, name);
}

void Packfile::MarkEmptyArrays(std::uint32_t at, const HkClass* cls) {
    ForEachHkMember(cls, [&](const HkMember& m) {
        if (m.type == HkType::TYPE_ARRAY) SetI32(at + m.offset + 12, static_cast<std::int32_t>(kDontDeallocate));
        else if (m.type == HkType::TYPE_STRUCT && m.arrSize == 0) MarkEmptyArrays(at + m.offset, FindHkClass(m.cls));
    });
}

std::uint32_t Packfile::NewObject(const HkClass* cls) {
    const std::uint32_t off = Append(cls->size);
    MarkEmptyArrays(off, cls);
    objects_[off] = cls->name;
    RegisterClass(cls->name, cls->signature);
    return off;
}

void Packfile::MoveRelocations(std::uint32_t from, std::uint32_t to, std::uint32_t n) {
    std::vector<std::pair<std::uint32_t, std::uint32_t>> locals;
    for (auto it = local_.lower_bound(from); it != local_.end() && it->first < from + n;) {
        locals.emplace_back(it->first - from + to, it->second);
        it = local_.erase(it);
    }
    std::vector<std::pair<std::uint32_t, Global>> globals;
    for (auto it = global_.lower_bound(from); it != global_.end() && it->first < from + n;) {
        globals.emplace_back(it->first - from + to, it->second);
        it = global_.erase(it);
    }
    for (const auto& [k, v] : locals) local_[k] = v;
    for (const auto& [k, v] : globals) global_[k] = v;
}

void Packfile::CopyRelocations(std::uint32_t from, std::uint32_t to, std::uint32_t n) {
    std::vector<std::pair<std::uint32_t, std::uint32_t>> locals;
    for (auto it = local_.lower_bound(from); it != local_.end() && it->first < from + n; ++it)
        locals.emplace_back(it->first - from + to, it->second);
    std::vector<std::pair<std::uint32_t, Global>> globals;
    for (auto it = global_.lower_bound(from); it != global_.end() && it->first < from + n; ++it)
        globals.emplace_back(it->first - from + to, it->second);
    for (const auto& [k, v] : locals) local_[k] = v;
    for (const auto& [k, v] : globals) global_[k] = v;
}

std::uint32_t Packfile::ArrayInsert(std::uint32_t at, std::uint32_t elem, std::int32_t index, std::int32_t n) {
    const std::uint32_t old = ArrayData(at);
    const std::int32_t size = old == kNone ? 0 : ArraySize(at);
    if (index < 0 || index > size) index = size;
    const std::uint32_t fresh = Append(static_cast<std::uint32_t>(size + n) * elem);
    if (old != kNone) {
        const std::uint32_t head = static_cast<std::uint32_t>(index) * elem;
        const std::uint32_t tail = static_cast<std::uint32_t>(size - index) * elem;
        std::memcpy(data_.data() + fresh, data_.data() + old, head);
        std::memcpy(data_.data() + fresh + head + n * elem, data_.data() + old + head, tail);
        MoveRelocations(old, fresh, head);
        MoveRelocations(old + head, fresh + head + n * elem, tail);
    }
    local_[at] = fresh;
    SetI32(at + 8, size + n);
    SetI32(at + 12, static_cast<std::int32_t>(static_cast<std::uint32_t>(size + n) | kDontDeallocate));
    return fresh + static_cast<std::uint32_t>(index) * elem;
}

std::uint32_t Packfile::Absorb(const Packfile& other, const std::map<std::uint32_t, std::uint32_t>& redirect,
                               const std::vector<std::uint32_t>& skip) {
    const std::uint32_t base = Append(other.Size());
    std::memcpy(data_.data() + base, other.data_.data(), other.data_.size());
    for (const auto& [src, dst] : other.local_) local_[src + base] = dst + base;
    for (const auto& [src, g] : other.global_) {
        if (g.section != kDataSection) continue;
        auto r = redirect.find(g.dst);
        global_[src + base] = {kDataSection, r != redirect.end() ? r->second : g.dst + base};
    }
    for (const auto& [off, name] : other.objects_) {
        if (redirect.count(off)) continue;
        bool skipped = false;
        for (std::uint32_t s : skip) skipped |= s == off;
        if (skipped) continue;
        objects_[off + base] = name;
        for (const auto& c : other.classes_)
            if (c.second == name) RegisterClass(name, c.first);
    }
    return base;
}

}  // namespace tesruntime
