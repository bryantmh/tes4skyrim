// Linked after the engine's files: the startup table's entries before this one are theirs.
#pragma section(".CRT$XCU", long, read)
extern __declspec(allocate(".CRT$XCU")) void (*g_engineGlobalsEnd)() = nullptr;
