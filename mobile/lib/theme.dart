/// The app's look (v1.33, D168): the web UI's colours, shadows, shapes and motion, for a phone.
///
/// Every colour comes from ui/web/src/theme.css and skins.css (the maps at the bottom are copied from them, with
/// the same token names), so the phone and the web always look alike. There are 8 looks: the 4 desktop characters
/// (Jarvis, Owl, Panda, Penguin), each in light and dark. Which one shows is decided by [looks]: light or dark
/// follows the phone unless pinned in the menu, and the character follows the PC's desktop character live
/// (`companion.character` in the snapshot and in setting events), as the web does.
///
///   final look = Look.of(context);   // in any widget
///   look.ink, look.reactor, look.shadowCard() …
library;

import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:material_ui/material_ui.dart';

// ---------- shape and motion (theme.css) ----------

const rSheet = 30.0; // the big page panel (34 on the web; a phone's screen corners are smaller)
const rCard = 22.0;
const ease = Cubic(0.22, 1, 0.36, 1); // --ease: quick start, calm landing
// No --spring on the phone (F150): sliding pills must stop exactly on their button, never overshoot.
const slide = Curves.easeOutCubic; // the pill and page slide: smooth, no bounce
const fast = Duration(milliseconds: 140);
const mid = Duration(milliseconds: 240); // a pill or page slide
const slow = Duration(milliseconds: 380); // rise-in, theme crossfade (620 on the web: shorter feels quicker on a phone)
const mono = 'monospace'; // Android's own monospace (the web's --mono list has no Android font)

/// A duration, or zero when Android's "Remove animations" is on (the web's prefers-reduced-motion rule).
/// Reads only that one setting of MediaQuery (F152): MediaQuery.of would rebuild the caller on every change, such
/// as each frame of the keyboard sliding up.
Duration motion(BuildContext context, Duration d) => MediaQuery.disableAnimationsOf(context) ? Duration.zero : d;

/// The characters with their own look; any other (an old Auren or Veyra, the plain orb) shows Jarvis.
const characters = ['jarvis', 'owl', 'panda', 'penguin'];

// ---------- one look ----------

/// One character in light or dark: its colour tokens and the shadows built from them.
/// A ThemeExtension, so a theme change (new character, light to dark) crossfades every colour smoothly.
class Look extends ThemeExtension<Look> {
  const Look(this.dark, this.c);

  /// Build a look the way the CSS cascades: the light base, then dark's changes, then the character's.
  factory Look.forCharacter(String character, bool dark) {
    final skin = characters.contains(character) ? character : 'jarvis';
    return Look(dark, {
      ..._light,
      if (dark) ..._dark,
      ...?_skins['$skin-${dark ? 'dark' : 'light'}'],
    });
  }

  final bool dark;
  final Map<String, Color> c; // token name (as in theme.css, without "--") -> colour

  static Look of(BuildContext context) => Theme.of(context).extension<Look>()!;

  // the tokens, by the names theme.css uses
  Color get pageGlow => c['page-glow']!; Color get pageA => c['page-a']!; Color get pageB => c['page-b']!;
  Color get sheetA => c['sheet-a']!; Color get sheetB => c['sheet-b']!;
  Color get cardA => c['card-a']!; Color get cardB => c['card-b']!; Color get cream2 => c['cream-2']!;
  Color get cream3 => c['cream-3']!; Color get creamEdge => c['cream-edge']!;
  Color get btnA => c['btn-a']!; Color get btnB => c['btn-b']!;
  Color get barA => c['bar-a']!; Color get barB => c['bar-b']!; Color get well => c['well']!;
  Color get onChoc => c['on-choc']!; Color get onChoc2 => c['on-choc-2']!;
  Color get knobA => c['knob-a']!; Color get knobB => c['knob-b']!; Color get knobInk => c['knob-ink']!;
  Color get strongA => c['strong-a']!; Color get strongB => c['strong-b']!;
  Color get strongInk => c['strong-ink']!; Color get strongInk2 => c['strong-ink-2']!;
  Color get ink => c['ink']!; Color get ink2 => c['ink-2']!; Color get ink3 => c['ink-3']!;
  Color get line => c['line']!; Color get focus => c['focus']!; Color get accent => c['accent']!;
  Color get coral => c['coral']!; Color get mint => c['mint']!; Color get green => c['green']!;
  Color get red => c['red']!; Color get redSoft => c['red-soft']!; Color get amber => c['amber']!;
  Color get amberInk => c['amber-ink']!; Color get amberSoft => c['amber-soft']!;
  Color get blue => c['blue']!; Color get taupe => c['taupe']!;
  Color get led => c['led']!; Color get ledGlow => c['led-glow']!; Color get ledOff => c['led-off']!;
  Color get metalA => c['metal-a']!; Color get metalB => c['metal-b']!; Color get dot => c['dot']!;
  Color get reactor => c['reactor']!; Color get reactorGlow => c['reactor-glow']!;
  Color get copperA => c['copper-a']!; Color get copperB => c['copper-b']!; Color get wellDark => c['well-dark']!;
  Color get shade => c['shade']!; Color get edgeGlow => c['edge-glow']!;

  /// The shadow colour at this strength: the theme's own tint in light (warm or cool), near black in dark.
  Color shadow(double light, double dark) =>
      this.dark ? Colors.black.withValues(alpha: dark) : shade.withValues(alpha: light);

  @override
  Look copyWith({bool? dark, Map<String, Color>? c}) => Look(dark ?? this.dark, c ?? this.c);

  /// The reactor's metal and copper, and the sheet's dot colour, switch at the middle of a crossfade instead of
  /// fading (F151): the reactor's still parts and the dot tile are drawn once per colour and reused, and a fade
  /// would redraw them every frame.
  static const _snap = {'metal-a', 'metal-b', 'copper-a', 'copper-b', 'well-dark', 'dot'};

  @override
  Look lerp(Look? other, double t) {
    if (other == null) return this;
    return Look(t < 0.5 ? dark : other.dark, {
      for (final k in c.keys)
        k: _snap.contains(k) ? (t < 0.5 ? c[k]! : other.c[k] ?? c[k]!) : Color.lerp(c[k], other.c[k] ?? c[k], t)!,
    });
  }
}

/// The Flutter theme for one look: Inter, the page colour, and Material's few remaining widgets in our colours.
ThemeData themeFor(Look look) {
  final scheme = ColorScheme.fromSeed(
    seedColor: look.strongB,
    brightness: look.dark ? Brightness.dark : Brightness.light,
  ).copyWith(primary: look.strongB, onPrimary: look.strongInk, surface: look.sheetA, onSurface: look.ink,
      error: look.red);
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    fontFamily: 'Inter',
    scaffoldBackgroundColor: Colors.transparent,
    textSelectionTheme: TextSelectionThemeData(cursorColor: look.reactor, selectionColor: look.coral.withValues(alpha: 0.3)),
    materialTapTargetSize: MaterialTapTargetSize.padded, // big touch targets (the app is used on the move)
    extensions: [look],
  );
}

// ---------- which look shows ----------

/// Light/dark pin and the PC's character. App-wide (one per app); main.dart rebuilds the theme when it changes.
class LookChoice extends ChangeNotifier {
  static const _storage = FlutterSecureStorage();
  static const _key = 'look';

  String pin = 'system'; // system | light | dark (the menu's switch; kept on the phone)
  String character = 'jarvis'; // the PC's desktop character (not saved: the PC tells us on every connect)

  ThemeMode get mode => switch (pin) { 'light' => ThemeMode.light, 'dark' => ThemeMode.dark, _ => ThemeMode.system };

  /// Read the saved pin (and the last character, so the first frame already has the right colours).
  Future<void> load() async {
    try {
      final saved = jsonDecode(await _storage.read(key: _key) ?? '{}') as Map<String, dynamic>;
      pin = saved['pin'] as String? ?? pin;
      character = saved['character'] as String? ?? character;
    } catch (_) {
      // nothing saved or unreadable: follow the phone, Jarvis colours
    }
    notifyListeners();
  }

  void setPin(String value) {
    pin = value;
    _save();
    notifyListeners();
  }

  /// The top bar's switch (D207): from the look shown now ([nowDark]) to the other one, kept as this phone's choice.
  void flip(bool nowDark) => setPin(nowDark ? 'light' : 'dark');

  /// A long press on the switch (D207): follow the phone's own light or dark setting again.
  void followPhone() => setPin('system');

  void setCharacter(String? value) {
    final next = characters.contains(value) ? value! : 'jarvis';
    if (next == character) return;
    character = next;
    _save();
    notifyListeners();
  }

  /// Keep the pin and character for the next start (a storage failure only costs that; never an error on screen).
  void _save() =>
      _storage.write(key: _key, value: jsonEncode({'pin': pin, 'character': character})).catchError((Object _) {});
}

/// The app's one LookChoice.
final looks = LookChoice();

// ---------- the colour tokens, copied from the web UI ----------
// The CSS cascade, in maps: _light is the base; _dark changes some of it; each character's map changes a few more.
// Jarvis dark has no map of its own: it is the base dark (theme.css "Graphite Reactor").

const _skins = {
  'jarvis-light': _jarvisLight,
  'owl-light': _owlLight, 'owl-dark': _owlDark,
  'panda-light': _pandaLight, 'panda-dark': _pandaDark,
  'penguin-light': _penguinLight, 'penguin-dark': _penguinDark,
};

// theme.css :root (the cream light base)
const _light = <String, Color>{
  'page-glow': Color(0xFFF6F1EA), 'page-a': Color(0xFFE9E2D7), 'page-b': Color(0xFFE2D9CC),
  'sheet-a': Color(0xFFF1ECE4), 'sheet-b': Color(0xFFEBE4DA), 'cream-2': Color(0xFFF8F5F0),
  'card-a': Color(0xFFF8F5F0), 'card-b': Color(0xFFF1ECE4), 'cream-3': Color(0xFFE7DFD3),
  'cream-edge': Color(0xD9FFFFFF), 'btn-a': Color(0xFFFBF8F4), 'btn-b': Color(0xFFECE5DB),
  'bar-a': Color(0xFF3B2E26), 'bar-b': Color(0xFF2A201A), 'well': Color(0xFF1F1713), 'on-choc': Color(0xFFF3ECE3),
  'on-choc-2': Color(0xFFB7A89C), 'knob-a': Color(0xFFF8F2EA), 'knob-b': Color(0xFFDCCFC1),
  'knob-ink': Color(0xFF3B2E26), 'strong-a': Color(0xFF514035), 'strong-b': Color(0xFF2A201A),
  'strong-ink': Color(0xFFF3ECE3), 'strong-ink-2': Color(0xFFB7A89C), 'ink': Color(0xFF2A211C),
  'ink-2': Color(0xFF6E6158), 'ink-3': Color(0xFFA3958A), 'line': Color(0x14503723), 'focus': Color(0xFF514035),
  'coral': Color(0xFFE0745E), 'coral-soft': Color(0x2EE0745E), 'accent': Color(0xFFE0745E),
  'mint': Color(0xFF6FC2AB), 'mint-soft': Color(0xFFD6EFE7), 'green': Color(0xFF4C9A67),
  'green-soft': Color(0x1F4C9A67), 'red': Color(0xFFCF5A49), 'red-soft': Color(0x1FCF5A49),
  'amber': Color(0xFFE3A73F), 'amber-ink': Color(0xFF9A6A12), 'amber-soft': Color(0x2EE3A73F),
  'blue': Color(0xFF4F7FE0), 'taupe': Color(0xFFB9A597), 'led': Color(0xFFD98F1F), 'led-glow': Color(0x73E3A032),
  'led-off': Color(0x293C2819), 'metal-a': Color(0xFFF4EEE7), 'metal-b': Color(0xFFB8AA9C), 'dot': Color(0x12503723),
  'reactor': Color(0xFF7FE3FF), 'reactor-glow': Color(0x996ED7FF), 'copper-a': Color(0xFFE6A66D),
  'copper-b': Color(0xFF87491F), 'well-dark': Color(0xFF100B08), 'shade': Color(0xFF4C321E),
  'edge-glow': Color(0x1FFFFFFF),
};

// theme.css [data-theme="dark"] ("Graphite Reactor", Jarvis dark)
const _dark = <String, Color>{
  'page-glow': Color(0xFF10171C), 'page-a': Color(0xFF0A0B0C), 'page-b': Color(0xFF070809),
  'sheet-a': Color(0xFF121416), 'sheet-b': Color(0xFF0F1113), 'cream-2': Color(0xFF1C2023),
  'card-a': Color(0xFF1B1E21), 'card-b': Color(0xFF15181A), 'cream-3': Color(0xFF060708),
  'cream-edge': Color(0x0FC8EBFF), 'btn-a': Color(0xFF252A2E), 'btn-b': Color(0xFF1A1D20),
  'bar-a': Color(0xFF1B1F22), 'bar-b': Color(0xFF121416), 'well': Color(0xFF040506), 'on-choc': Color(0xFFE8ECEF),
  'on-choc-2': Color(0xFF8A949C), 'knob-a': Color(0xFFEEF2F4), 'knob-b': Color(0xFFAEB8BF),
  'knob-ink': Color(0xFF0E1215), 'strong-a': Color(0xFF7AE4FF), 'strong-b': Color(0xFF22B3E0),
  'strong-ink': Color(0xFF021118), 'strong-ink-2': Color(0xFF0B4A5E), 'ink': Color(0xFFE8ECEF),
  'ink-2': Color(0xFF9AA5AD), 'ink-3': Color(0xFF66717A), 'line': Color(0x12AAD7FF), 'focus': Color(0xFF4FD8FF),
  'accent': Color(0xFF4FD8FF), 'coral-soft': Color(0x33E0745E), 'mint-soft': Color(0x1C4FD8FF),
  'green': Color(0xFF5FD39A), 'green-soft': Color(0x245FD39A), 'red': Color(0xFFFF6B5E),
  'red-soft': Color(0x24FF6B5E), 'amber-ink': Color(0xFFFFC160), 'amber-soft': Color(0x24FFB340),
  'taupe': Color(0xFF7D8890), 'led': Color(0xFFFFB340), 'led-glow': Color(0x80FFB340), 'led-off': Color(0x14C8E6FF),
  'metal-a': Color(0xFF9AA4AB), 'metal-b': Color(0xFF262B30), 'dot': Color(0x0DA0D2FF),
  'edge-glow': Color(0x244FD8FF),
};

// skins.css jarvis light
const _jarvisLight = <String, Color>{
  'page-glow': Color(0xFFFFFFFF), 'page-a': Color(0xFFE9EDF0), 'page-b': Color(0xFFDDE3E8),
  'sheet-a': Color(0xFFF2F5F7), 'sheet-b': Color(0xFFE8EDF0), 'cream-2': Color(0xFFF8FAFB),
  'card-a': Color(0xFFFBFCFD), 'card-b': Color(0xFFF1F4F6), 'cream-3': Color(0xFFE1E6EA),
  'cream-edge': Color(0xE6FFFFFF), 'btn-a': Color(0xFFFFFFFF), 'btn-b': Color(0xFFE8EDF0),
  'bar-a': Color(0xFF252B31), 'bar-b': Color(0xFF171B1F), 'well': Color(0xFF0B0E11), 'on-choc': Color(0xFFE8EEF2),
  'on-choc-2': Color(0xFF93A0AA), 'knob-a': Color(0xFFF4F7F9), 'knob-b': Color(0xFFC3CCD3),
  'knob-ink': Color(0xFF1A2026), 'strong-a': Color(0xFF2BBFE8), 'strong-b': Color(0xFF0E8FBF),
  'strong-ink': Color(0xFFFFFFFF), 'strong-ink-2': Color(0xFFD4F3FF), 'ink': Color(0xFF1B2228),
  'ink-2': Color(0xFF5B6873), 'ink-3': Color(0xFF8F9BA5), 'line': Color(0x171E3246), 'focus': Color(0xFF0E8FBF),
  'accent': Color(0xFF0AA5CC), 'mint-soft': Color(0xFFD8F3FB), 'led': Color(0xFFD9951F),
  'led-glow': Color(0x73D9951F), 'led-off': Color(0x241E3246), 'metal-a': Color(0xFFF3F5F7),
  'metal-b': Color(0xFF9AA6B0), 'dot': Color(0x121E3246), 'shade': Color(0xFF142332), 'edge-glow': Color(0x2E7FE3FF),
  'reactor': Color(0xFF4FD8FF), 'reactor-glow': Color(0x8C4FD8FF),
};

// skins.css owl light
const _owlLight = <String, Color>{
  'accent': Color(0xFF7C5CD6), 'mint-soft': Color(0x247C5CD6), 'focus': Color(0xFF7C5CD6), 'led': Color(0xFFE39A1F),
  'led-glow': Color(0x73E39A1F), 'reactor': Color(0xFFA98BFF), 'reactor-glow': Color(0x8CA98BFF),
};

// skins.css owl dark
const _owlDark = <String, Color>{
  'page-glow': Color(0xFF1F1530), 'page-a': Color(0xFF120D0B), 'page-b': Color(0xFF0C0908),
  'sheet-a': Color(0xFF191311), 'sheet-b': Color(0xFF140F0D), 'cream-2': Color(0xFF241B17),
  'card-a': Color(0xFF241C18), 'card-b': Color(0xFF1D1613), 'cream-3': Color(0xFF0A0706),
  'cream-edge': Color(0x0FFFE1C8), 'btn-a': Color(0xFF2E241F), 'btn-b': Color(0xFF231B17),
  'bar-a': Color(0xFF2A201B), 'bar-b': Color(0xFF1C1512), 'well': Color(0xFF090605), 'on-choc': Color(0xFFF1E7DC),
  'on-choc-2': Color(0xFFA8978A), 'knob-a': Color(0xFFF0DCB0), 'knob-b': Color(0xFFC9A46A),
  'knob-ink': Color(0xFF2A1A0E), 'strong-a': Color(0xFFB79CFF), 'strong-b': Color(0xFF7C5CD6),
  'strong-ink': Color(0xFFFFFFFF), 'strong-ink-2': Color(0xFFE6DCFF), 'ink': Color(0xFFF1E7DC),
  'ink-2': Color(0xFFB5A395), 'ink-3': Color(0xFF7E6E62), 'line': Color(0x12FFE1C8), 'focus': Color(0xFFB79CFF),
  'accent': Color(0xFFB79CFF), 'mint-soft': Color(0x1FB79CFF), 'led': Color(0xFFF5A623),
  'led-glow': Color(0x80F5A623), 'led-off': Color(0x14FFE1C8), 'metal-a': Color(0xFFC9A46A),
  'metal-b': Color(0xFF4A3524), 'dot': Color(0x0BFFDCBE), 'edge-glow': Color(0x29B79CFF),
  'reactor': Color(0xFFB79CFF), 'reactor-glow': Color(0x99B79CFF),
};

// skins.css panda light
const _pandaLight = <String, Color>{
  'page-glow': Color(0xFFFFFFFF), 'page-a': Color(0xFFEFEFEC), 'page-b': Color(0xFFE4E4E0),
  'sheet-a': Color(0xFFF7F7F5), 'sheet-b': Color(0xFFEFEFEC), 'cream-2': Color(0xFFFCFCFB),
  'card-a': Color(0xFFFFFFFF), 'card-b': Color(0xFFF5F5F2), 'cream-3': Color(0xFFE6E6E2),
  'cream-edge': Color(0xF2FFFFFF), 'btn-a': Color(0xFFFFFFFF), 'btn-b': Color(0xFFECECEA),
  'bar-a': Color(0xFF262626), 'bar-b': Color(0xFF141414), 'well': Color(0xFF050505), 'on-choc': Color(0xFFF2F2F0),
  'on-choc-2': Color(0xFF9A9A96), 'knob-a': Color(0xFFFFFFFF), 'knob-b': Color(0xFFD6D6D0),
  'knob-ink': Color(0xFF141414), 'strong-a': Color(0xFF3A3A3A), 'strong-b': Color(0xFF141414),
  'strong-ink': Color(0xFFFFFFFF), 'strong-ink-2': Color(0xFFBDBDB8), 'ink': Color(0xFF161616),
  'ink-2': Color(0xFF5E5E5A), 'ink-3': Color(0xFF96968F), 'line': Color(0x14000000), 'focus': Color(0xFF3F9A4A),
  'accent': Color(0xFF3F9A4A), 'mint-soft': Color(0xFFE3F4E2), 'led': Color(0xFFE8817A),
  'led-glow': Color(0x73E8817A), 'led-off': Color(0x1F000000), 'metal-a': Color(0xFFFAFAFA),
  'metal-b': Color(0xFFA9A9A3), 'dot': Color(0x0F000000), 'shade': Color(0xFF141414), 'edge-glow': Color(0x24FFFFFF),
  'reactor': Color(0xFF8FD694), 'reactor-glow': Color(0x8C8FD694),
};

// skins.css panda dark
const _pandaDark = <String, Color>{
  'page-glow': Color(0xFF121A14), 'page-a': Color(0xFF0B0C0B), 'page-b': Color(0xFF080908),
  'sheet-a': Color(0xFF121412), 'sheet-b': Color(0xFF0F110F), 'cream-2': Color(0xFF1B1E1B),
  'card-a': Color(0xFF1B1E1B), 'card-b': Color(0xFF151715), 'cream-3': Color(0xFF060706),
  'cream-edge': Color(0x0FE6FFE6), 'btn-a': Color(0xFF252925), 'btn-b': Color(0xFF1A1D1A),
  'bar-a': Color(0xFF1C1F1C), 'bar-b': Color(0xFF121412), 'well': Color(0xFF050605), 'on-choc': Color(0xFFECEFE9),
  'on-choc-2': Color(0xFF919A8F), 'knob-a': Color(0xFFF7F5EF), 'knob-b': Color(0xFFC9C6BC),
  'knob-ink': Color(0xFF151515), 'strong-a': Color(0xFFA8E6AC), 'strong-b': Color(0xFF5FBF6B),
  'strong-ink': Color(0xFF08200C), 'strong-ink-2': Color(0xFF2F6B38), 'ink': Color(0xFFECEFE9),
  'ink-2': Color(0xFFA0A99D), 'ink-3': Color(0xFF6B7369), 'line': Color(0x12DCFFDC), 'focus': Color(0xFF8FD694),
  'accent': Color(0xFF8FD694), 'mint-soft': Color(0x1F8FD694), 'led': Color(0xFFF4A6A0),
  'led-glow': Color(0x80F4A6A0), 'led-off': Color(0x14E6FFE6), 'metal-a': Color(0xFFD9D7CF),
  'metal-b': Color(0xFF2B2D2B), 'dot': Color(0x0BDCFFDC), 'edge-glow': Color(0x248FD694),
  'reactor': Color(0xFF8FD694), 'reactor-glow': Color(0x998FD694),
};

// skins.css penguin light
const _penguinLight = <String, Color>{
  'page-glow': Color(0xFFFFFFFF), 'page-a': Color(0xFFE6EEF6), 'page-b': Color(0xFFD9E4EF),
  'sheet-a': Color(0xFFEEF4FA), 'sheet-b': Color(0xFFE5EDF5), 'cream-2': Color(0xFFF7FAFD),
  'card-a': Color(0xFFFAFCFE), 'card-b': Color(0xFFEFF4F9), 'cream-3': Color(0xFFDDE6EF),
  'cream-edge': Color(0xE6FFFFFF), 'btn-a': Color(0xFFFFFFFF), 'btn-b': Color(0xFFE6EDF4),
  'bar-a': Color(0xFF1D2A45), 'bar-b': Color(0xFF121C33), 'well': Color(0xFF070D1B), 'on-choc': Color(0xFFEDF2F8),
  'on-choc-2': Color(0xFF93A3BB), 'knob-a': Color(0xFFFFFFFF), 'knob-b': Color(0xFFCCD7E3),
  'knob-ink': Color(0xFF121C33), 'strong-a': Color(0xFFFF9F43), 'strong-b': Color(0xFFE8761C),
  'strong-ink': Color(0xFFFFFFFF), 'strong-ink-2': Color(0xFFFFE2C4), 'ink': Color(0xFF142036),
  'ink-2': Color(0xFF56657C), 'ink-3': Color(0xFF8E9BB0), 'line': Color(0x17142850), 'focus': Color(0xFFE8761C),
  'accent': Color(0xFFE8761C), 'mint-soft': Color(0xFFFFE9D4), 'led': Color(0xFFFF8F2E),
  'led-glow': Color(0x73FF8F2E), 'led-off': Color(0x21142850), 'metal-a': Color(0xFFF5F8FB),
  'metal-b': Color(0xFF9FB0C4), 'dot': Color(0x0F142850), 'shade': Color(0xFF142346), 'edge-glow': Color(0x24FFFFFF),
  'reactor': Color(0xFFFFA14D), 'reactor-glow': Color(0x8CFF9F43),
};

// skins.css penguin dark
const _penguinDark = <String, Color>{
  'page-glow': Color(0xFF0F1A30), 'page-a': Color(0xFF070B14), 'page-b': Color(0xFF05080F),
  'sheet-a': Color(0xFF0D1322), 'sheet-b': Color(0xFF0A101C), 'cream-2': Color(0xFF152035),
  'card-a': Color(0xFF141E33), 'card-b': Color(0xFF101829), 'cream-3': Color(0xFF04070D),
  'cream-edge': Color(0x0FC8E1FF), 'btn-a': Color(0xFF1C2840), 'btn-b': Color(0xFF141E33),
  'bar-a': Color(0xFF17213A), 'bar-b': Color(0xFF0F172B), 'well': Color(0xFF03060C), 'on-choc': Color(0xFFE9F0F8),
  'on-choc-2': Color(0xFF8B9AB0), 'knob-a': Color(0xFFF7F9FC), 'knob-b': Color(0xFFC4CFDC),
  'knob-ink': Color(0xFF0D1526), 'strong-a': Color(0xFFFFB76B), 'strong-b': Color(0xFFFF8A2A),
  'strong-ink': Color(0xFF261100), 'strong-ink-2': Color(0xFF6B3A10), 'ink': Color(0xFFE9F0F8),
  'ink-2': Color(0xFF9DAABC), 'ink-3': Color(0xFF66748A), 'line': Color(0x14B4D2FF), 'focus': Color(0xFFFF9F43),
  'accent': Color(0xFFFF9F43), 'mint-soft': Color(0x1CFF9F43), 'led': Color(0xFFFF9F43),
  'led-glow': Color(0x80FF9F43), 'led-off': Color(0x14C8E1FF), 'red': Color(0xFFE0483E),
  'metal-a': Color(0xFFC4CFDC), 'metal-b': Color(0xFF1F2A40), 'dot': Color(0x0DB4D2FF),
  'edge-glow': Color(0x24FF9F43), 'reactor': Color(0xFFFFA14D), 'reactor-glow': Color(0x99FF9F43),
};

