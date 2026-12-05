#include "peers.h"

namespace tesruntime {

Peers& PeerCalls() {
    static Peers peers;
    return peers;
}

}  // namespace tesruntime
