import { argbFromHex, hexFromArgb, themeFromSourceColor, applyTheme } from "@material/material-color-utilities";

export const SEED = "#1a73e8"; // Google blue
const POSITIVE = "#2e7d32"; // M3 has no success role; this custom colour is harmonised with the seed

/** Generate the Material 3 tonal palette from the seed and apply it as --md-sys-color-* variables, plus the custom "positive" roles. */
export function installTheme(target: HTMLElement = document.body): () => void {
  const theme = themeFromSourceColor(argbFromHex(SEED), [{ name: "positive", value: argbFromHex(POSITIVE), blend: true }]);
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  const apply = () => {
    applyTheme(theme, { target, dark: media.matches });
    // The library version in use predates the M3 "surface container" roles, so they are made here from the neutral
    // palette with the tones that the spec gives: [light, dark] for each role.
    const containers: Record<string, [number, number]> = {
      "surface-container-lowest": [100, 4], "surface-container-low": [96, 10], "surface-container": [94, 12],
      "surface-container-high": [92, 17], "surface-container-highest": [90, 22],
    };
    for (const [name, [light, dark]] of Object.entries(containers)) {
      target.style.setProperty(`--md-sys-color-${name}`, hexFromArgb(theme.palettes.neutral.tone(media.matches ? dark : light)));
    }
    const roles = theme.customColors[0][media.matches ? "dark" : "light"];
    target.style.setProperty("--md-sys-color-positive", hexFromArgb(roles.color));
    target.style.setProperty("--md-sys-color-on-positive", hexFromArgb(roles.onColor));
    target.style.setProperty("--md-sys-color-positive-container", hexFromArgb(roles.colorContainer));
    target.style.setProperty("--md-sys-color-on-positive-container", hexFromArgb(roles.onColorContainer));
  };
  apply();
  media.addEventListener("change", apply);
  return () => media.removeEventListener("change", apply);
}
