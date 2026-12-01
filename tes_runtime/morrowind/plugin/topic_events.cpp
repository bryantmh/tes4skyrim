#include "topic_events.h"

#include <string>

#include <components/misc/strings/lower.hpp>

#include "dialogue_state.h"
#include "log.h"
#include "main_thread.h"
#include "mod_event.h"
#include "scope.h"
#include "store.h"

namespace tesruntime::mw {

namespace {

// What the converter's TES4Polyfill.LearnTopic sends; strArg is the topic's
// display name, which is a TES3 topic's id.
constexpr const char* kLearnEvent = "TES3LearnTopic";
// What TES4Polyfill.SayLine sends around its wait for a line to begin.
constexpr const char* kLineAsked = "TES4LineAsked";
constexpr const char* kLineSettled = "TES4LineSettled";

// Whether the event was one of the two line events, which are acted on at once: the wait they bracket
// is over within a few frames of a paced game.
bool LineEvent(const char* name) {
    const bool asked = _stricmp(name, kLineAsked) == 0;
    if (!asked && _stricmp(name, kLineSettled) != 0) return false;
    if (Hooks().holdPaceForLine) Hooks().holdPaceForLine(asked);
    return true;
}

class TopicSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (!event || !event->eventName || LineEvent(event->eventName)) return 0;
        if (!event->strArg || _stricmp(event->eventName, kLearnEvent) != 0) return 0;
        std::string name = event->strArg;
        PostToMainThread([name]() { LearnTopicByName(name); });
        return 0;
    }
};

TopicSink g_sink;

}  // namespace

bool LearnTopicByName(const std::string& name) {
    const auto it = Topics().find(Misc::StringUtils::lowerCase(name));
    if (it == Topics().end() || it->second.type != DialType::Topic) return false;
    for (const int layer : it->second.layers) {
        const LayerScope scope(layer);
        State().LearnTopic(it->second.id);
    }
    return true;
}

bool InstallTopicEvents(SKSEMessagingInterface* messaging) {
    return AddModEventSink(messaging, &g_sink, "topic");
}

}  // namespace tesruntime::mw
