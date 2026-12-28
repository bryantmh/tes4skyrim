#include "menu_widgets.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <iterator>
#include <vector>

#include <components/misc/utf8stream.hpp>

#include "menu_layout.h"

namespace tesruntime::mw {

namespace {

const layout::Palette* g_colors = &layout::kMorrowindColors;

// The open movie's own face's advances (FONT_EM units), when it carries one
// (a Fallout look's Monofonto); empty measures with MysticCards' compiled table.
struct Face {
    int em = 0;
    std::vector<char32_t> codes;
    std::vector<int> advances;
};
Face g_face;

// Parses the movie's FontMetrics text, "em ascent descent leading|code:advance,...", codes ascending.
Face ParseFace(const std::string& text) {
    Face face;
    const std::size_t bar = text.find('|');
    if (bar == std::string::npos) return face;
    face.em = std::atoi(text.c_str());
    for (std::size_t at = bar + 1; at < text.size();) {
        char* end = nullptr;
        const long code = std::strtol(text.c_str() + at, &end, 10);
        if (*end != ':') break;
        const long advance = std::strtol(end + 1, &end, 10);
        face.codes.push_back(static_cast<char32_t>(code));
        face.advances.push_back(static_cast<int>(advance));
        at = static_cast<std::size_t>(end - text.c_str()) + 1;
    }
    if (face.em <= 0 || face.codes.empty()) face = Face{};
    return face;
}

int TrackLength(const Rect& bar) {
    return bar.h - layout::kScrollTrackTop - layout::kScrollTrackBottom -
           layout::kThumbH;
}

// Where the thumb's top edge sits with the view `fraction` of the way down.
double ThumbTop(const Rect& bar, double fraction) {
    return bar.y + layout::kScrollTrackTop +
           std::clamp(fraction, 0.0, 1.0) * TrackLength(bar);
}

}  // namespace

const layout::Palette& Colors() { return *g_colors; }

void PickColors(CustomMenu& menu) {
    double x = 0;
    std::string metrics;
    g_face = menu.GetText(layout::kFontMetricsField, &metrics) ? ParseFace(metrics) : Face{};
    g_colors = &layout::kMorrowindColors;
    for (const auto& look : layout::kStyleColors) {
        if (menu.GetNumber(look.marker, &x)) {
            g_colors = &look.colors;
            return;
        }
    }
}

void PushScrollbar(CustomMenu& menu, const Rect& bar, const std::string& barPath,
                   const std::string& thumbPath, bool visible, double fraction) {
    menu.SetNumber((barPath + "._visible").c_str(), visible ? 1 : 0);
    menu.SetNumber((thumbPath + "._visible").c_str(), visible ? 1 : 0);
    if (!visible) return;
    menu.SetNumber((thumbPath + "._y").c_str(), ThumbTop(bar, fraction));
}

int ScrollClick(const Rect& bar, double y, double fraction, int page) {
    if (y < bar.y + layout::kScrollEnd) return -1;
    if (y >= bar.y + bar.h - layout::kScrollEnd) return 1;
    const double thumbTop = ThumbTop(bar, fraction);
    if (y < thumbTop) return -page;
    if (y >= thumbTop + layout::kThumbH) return page;
    return 0;
}

bool ThumbDrag::Begin(const Rect& on, double x, double y, double fraction) {
    const double top = ThumbTop(on, fraction);
    if (!on.Contains(x, y) || y < top || y >= top + layout::kThumbH) return false;
    bar = &on;
    grab = y - top;
    return true;
}

double ThumbDrag::Fraction(double y) const {
    const int track = bar ? TrackLength(*bar) : 0;
    if (track <= 0) return 0;
    return std::clamp((y - grab - bar->y - layout::kScrollTrackTop) / track, 0.0, 1.0);
}

int ListPane::Range() const { return std::max(0, count - rows); }

double ListPane::Fraction() const { return Range() > 0 ? static_cast<double>(top) / Range() : 0; }

void ListPane::Scroll(int by) { top = std::clamp(top + by, 0, Range()); }

int ListPane::RowAt(double x, double y) const {
    if (!view.Contains(x, y)) return -1;
    const int row = top + (static_cast<int>(y) - view.y) / rowH;
    return row < count && row < top + rows ? row : -1;
}

bool ListPane::Click(double x, double y) {
    const int row = RowAt(x, y);
    if (row >= 0) {
        chosen = row;
        return true;
    }
    if (!bar.Contains(x, y) || Range() == 0) return false;
    if (!drag.Begin(bar, x, y, Fraction())) Scroll(ScrollClick(bar, y, Fraction(), rows));
    return true;
}

void ListPane::Follow(double y) {
    if (drag.Active()) top = static_cast<int>(std::lround(drag.Fraction(y) * Range()));
}

void ListPane::Wheel(double x, double y, double delta) {
    if (view.Contains(x, y) || bar.Contains(x, y)) Scroll(-static_cast<int>(delta));
}

void ListPane::Push(CustomMenu& menu, const std::vector<std::string>& names) const {
    for (int r = 0; r < rows; ++r) {
        const int index = top + r;
        const std::string row = "_root.Row" + std::to_string(r);
        menu.SetText((row + ".text").c_str(), index < count ? names[index].c_str() : "");
        unsigned color = Colors().normal;
        if (index == hover) color = Colors().normalOver;
        if (index == chosen) color = Colors().normalPressed;
        menu.SetNumber((row + ".textColor").c_str(), color);
    }
    PushScrollbar(menu, bar, "_root.ListScroll", "_root.ListThumb", Range() > 0, Fraction());
}

char32_t NextChar(const std::string& text, std::size_t& i) {
    const auto* start = reinterpret_cast<Utf8Stream::Point>(text.data());
    const auto [code, next] = Utf8Stream::decode(start + i, start + text.size());
    i = static_cast<std::size_t>(next - start);
    return code;
}

double CharWidth(char32_t c) {
    if (!g_face.codes.empty()) {
        const auto first = g_face.codes.begin(), last = g_face.codes.end();
        auto found = std::lower_bound(first, last, c);
        if (found == last || *found != c) found = std::lower_bound(first, last, U'?');
        if (found == last) return 0;
        return g_face.advances[found - first] * static_cast<double>(layout::kFontPx) / g_face.em;
    }
    const auto* first = std::begin(layout::kGlyphCode);
    const auto* last = std::end(layout::kGlyphCode);
    const auto* found = std::lower_bound(first, last, c);
    if (found == last || *found != c) found = std::lower_bound(first, last, U'?');
    return layout::kAdvance[found - first] * static_cast<double>(layout::kFontPx) /
           layout::kFontEm;
}

double TextWidth(const std::string& text) {
    double width = 0;
    for (std::size_t i = 0; i < text.size();) width += CharWidth(NextChar(text, i));
    return width;
}

std::string HexColor(unsigned rgb) {
    char buf[16];
    std::snprintf(buf, sizeof(buf), "#%06X", rgb);
    return buf;
}

std::string HtmlText(const std::string& text) {
    std::string html;
    for (char c : text) {
        if (c == '\r') continue;
        if (c == '\n') {
            html += "<br>";
        } else if (c == '&') {
            html += "&amp;";
        } else if (c == '<') {
            html += "&lt;";
        } else if (c == '>') {
            html += "&gt;";
        } else {
            html += c;
        }
    }
    return html;
}

std::string HtmlColored(const std::string& text, unsigned rgb) {
    return "<font color=\"" + HexColor(rgb) + "\">" + HtmlText(text) + "</font>";
}

}  // namespace tesruntime::mw
