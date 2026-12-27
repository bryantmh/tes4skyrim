// Which look and icon set the converted games' menus open in. The TESRuntime mod
// ships each menu once per look (`<movie>-<look>.swf`), and once per look and
// icon set where it shows icons (`<movie>-<look>-<icons>.swf`); the [Menus]
// settings pick one each time a menu opens.
// See: docs/commentary/morrowind_runtime.md#menu-variants

#pragma once

namespace tesruntime {

// Bit i set: look or icon set i of the settings' order is shipped.
int MenuStylesShipped();
int MenuIconsShipped();

// The look and icon set chosen in the converter's window, played while the
// player has chosen none.
int DefaultMenuStyle();
int DefaultMenuIcons();

// Whether `movie` is in Data\Interface, in the look it would open in.
bool MenuMovieShipped(const char* movie);

// Watches the [Menus] settings and has every custom menu open in them.
void InstallMenuStyle();

}  // namespace tesruntime
