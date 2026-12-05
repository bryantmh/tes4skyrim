#include "session.h"

#include <algorithm>
#include <cctype>

#include <components/translation/translation.hpp>
#include <openmw/mwdialogue/keywordsearch.hpp>

#include "filter.h"
#include "scope.h"

namespace tesruntime::mw {

namespace {

std::string Lower(std::string text) {
    std::transform(text.begin(), text.end(), text.begin(),
                   [](unsigned char c) { return static_cast<char>(::tolower(c)); });
    return text;
}

bool IEqual(const std::string& a, const std::string& b) {
    return a.size() == b.size() && Lower(a) == Lower(b);
}

// The actor whose result script hands out the starting topics. Morrowind's
// census officer; the id is the game's, not ours.
constexpr const char* kChargenActor = "chargen captain";

// Every `AddTopic <name>` in a result script, names unquoted.
void CollectAddTopic(const std::string& script,
                     std::vector<std::string>* out) {
    const std::string lower = Lower(script);
    std::size_t at = 0;
    while ((at = lower.find("addtopic", at)) != std::string::npos) {
        std::size_t i = at + 8;
        at = i;
        while (i < script.size() && (script[i] == ' ' || script[i] == ',' ||
                                     script[i] == '\t')) {
            ++i;
        }
        const bool quoted = i < script.size() && script[i] == '"';
        if (quoted) ++i;
        const std::size_t start = i;
        while (i < script.size() && script[i] != '\r' && script[i] != '\n' &&
               (quoted ? script[i] != '"' : true)) {
            ++i;
        }
        std::string name = script.substr(start, i - start);
        while (!name.empty() && (name.back() == ' ' || name.back() == '\t')) {
            name.pop_back();
        }
        if (!name.empty()) out->push_back(name);
    }
}

Reply MakeReply(const std::string& topic, const Info* info,
                const ActorView& actor) {
    Reply reply;
    reply.topic = topic;
    if (!info) return reply;
    reply.text = info->response;
    reply.voice = info->voice;
    reply.resultScript = info->resultScript;
    return reply;
}

}  // namespace

std::vector<int> JournalPages(const std::string& quest) {
    std::vector<int> pages;
    const auto found = Topics().find(Lower(quest));
    if (found == Topics().end() || found->second.type != DialType::Journal) {
        return pages;
    }
    for (const Info& info : found->second.infos) pages.push_back(info.journalIndex);
    std::sort(pages.begin(), pages.end());
    pages.erase(std::unique(pages.begin(), pages.end()), pages.end());
    return pages;
}

std::vector<TopicEntry> OfferedTopics(const ActorView& actor,
                                      const std::vector<std::string>& known) {
    std::vector<TopicEntry> out;
    for (const auto& entry : Topics()) {
        const Topic& topic = entry.second;
        // Only plain topics reach the list: greetings fire on their own,
        // journal entries are the quest log, and voice/persuasion are the
        // engine's own channels.
        if (topic.type != DialType::Topic || !TopicVisible(topic)) continue;
        if (SelectInfo(topic, actor, -1).info == nullptr) continue;
        TopicEntry row;
        row.id = topic.id;
        row.isNew = std::find(known.begin(), known.end(), topic.id) ==
                    known.end();
        out.push_back(std::move(row));
    }
    std::sort(out.begin(), out.end(),
              [](const TopicEntry& a, const TopicEntry& b) {
                  return Lower(a.id) < Lower(b.id);
              });
    return out;
}

Reply Greet(const ActorView& actor) {
    // Greetings live in several topics (Greeting 0..9) ordered by urgency;
    // the first that answers wins, which is what makes a quest greeting
    // interrupt the ordinary one.
    std::vector<const Topic*> greetings;
    for (const auto& entry : Topics()) {
        if (entry.second.type == DialType::Greeting &&
            TopicVisible(entry.second)) {
            greetings.push_back(&entry.second);
        }
    }
    std::sort(greetings.begin(), greetings.end(),
              [](const Topic* a, const Topic* b) {
                  return Lower(a->id) < Lower(b->id);
              });
    for (const Topic* topic : greetings) {
        const FilterResult result = SelectInfo(*topic, actor, -1);
        if (result.info) return MakeReply(topic->id, result.info, actor);
    }
    return Reply();
}

Reply Answer(const std::string& topic, const ActorView& actor, int choice) {
    const Topic* found = FindTopic(topic);
    if (!found) return Reply();
    return MakeReply(found->id, SelectInfo(*found, actor, choice).info, actor);
}

Reply ServiceRefusal(int service, const ActorView& actor) {
    const Topic* found = FindTopic("Service Refusal");
    if (!found) return Reply();
    return MakeReply(found->id, SelectInfo(*found, actor, service, true).info,
                     actor);
}

const char* ChargenActor() { return kChargenActor; }

std::vector<std::string> ChargenTopics() {
    std::vector<std::string> out;
    for (const auto& entry : Topics()) {
        for (const Info* info : ViewInfos(entry.second)) {
            if (IEqual(info->actor, kChargenActor)) {
                CollectAddTopic(info->resultScript, &out);
            }
        }
    }
    std::sort(out.begin(), out.end());
    out.erase(std::unique(out.begin(), out.end()), out.end());
    return out;
}

std::vector<std::string> MentionedTopics(const std::string& text,
                                         const ActorView& actor) {
    MWDialogue::KeywordSearch search;
    for (const auto& entry : Topics()) {
        if (TopicVisible(entry.second)) {
            search.seed(Translations().topicKeyword(entry.second.id),
                        entry.second.id);
        }
    }
    std::vector<std::string> out;
    for (const auto& match : search.parseHyperText(text, Translations())) {
        const Topic* topic = FindTopic(match.mTopicId);
        if (topic && topic->type == DialType::Topic &&
            SelectInfo(*topic, actor, -1).info != nullptr) {
            out.push_back(topic->id);
        }
    }
    return out;
}

const Translation::Storage& Translations() {
    static const Translation::Storage storage;
    return storage;
}

}  // namespace tesruntime::mw
