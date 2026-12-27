// Enderal's Hero Menu, which its DLL opens wherever Skyrim would open the perks menu: a movie of
// SkyUI's shared "CustomMenu", known by its own root clip. The character sheet opens over it.
// See: docs/commentary/enderal.md#hero-menu

#pragma once

namespace tesruntime::mw {

// Whether the Hero Menu is open. At UI time: it reads the movie.
bool HeroMenuOpen();

// Has Cancel and the Hero Menu's own key call `close` while `covered`, and reach no menu then:
// Enderal's DLL closes the Hero Menu on both, whatever lies over it. Call while the Hero Menu is
// open, so the hook lands over Enderal's own; later calls do nothing.
void GuardHeroMenu(bool (*covered)(), void (*close)());

}  // namespace tesruntime::mw
