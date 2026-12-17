/// The bigger Settings sections (v1.32 part 1, D175): WhatsApp and Advanced.
///
/// WhatsApp is only a link here (v1.46 part 13, D314): its page (whatsapp_page.dart) holds the replies waiting, the
/// scheduled sends, the groups and everything else, and is also reached from the PC tab. Advanced: every other
/// setting, drawn from the PC's schema (kind, choices, range, help), grouped by section; a protected one is read-only.
library;

import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'icons.dart';
import 'pc.dart';
import 'settings.dart';
import 'state.dart';
import 'theme.dart';
import 'whatsapp_page.dart';

// ---------- WhatsApp ----------

/// The WhatsApp section of Settings: one button that opens the WhatsApp page.
class WhatsAppLink extends StatelessWidget {
  const WhatsAppLink(this.d, {super.key, this.link});
  final SettingsData d;
  final PcLink? link; // the offline banner on the page

  @override
  Widget build(BuildContext context) => Group('WhatsApp', [
        Row2(label: 'Replies waiting, scheduled sends, groups and limits', inline: true,
            control: PressButton(label: 'Open', icon: AppIcons.chat, onTap: () => openWhatsAppPage(context, d, link))),
      ]);
}


// ---------- Advanced ----------

/// What is wrong with [text] for a number setting [row] (its kind and range), or null when it is fine.
String? checkNumber(Map<String, dynamic> row, String text) {
  final whole = row['kind'] == 'int';
  final n = whole ? int.tryParse(text) : double.tryParse(text);
  final min = row['min'] as num?, max = row['max'] as num?;
  if (n == null) return whole ? 'A whole number' : 'A number';
  if ((min != null && n < min) || (max != null && n > max)) return 'From $min to $max';
  return null;
}

/// Every setting from the PC's schema, grouped by section, each with the control its kind needs.
class AdvancedSection extends StatelessWidget {
  const AdvancedSection(this.d, {super.key});
  final SettingsData d;

  Widget _row(Map<String, dynamic> row) {
    final key = row['key'] as String, value = d[key] ?? row['default'];
    // F167: "idle_minutes" -> "Idle minutes", and no help line that only repeats the label ("speed / speed")
    final words = key.split('.').last.replaceAll('_', ' ');
    final label = '${words[0].toUpperCase()}${words.substring(1)}';
    final help = '${row['help'] ?? ''}'.toLowerCase() == words.toLowerCase() ? '' : '${row['help'] ?? ''}';
    if (row['protected'] == true) {  // F167: a switch reads On / Off, not "true"
      return ReadOnlyRow(label: label, value: value is bool ? (value ? 'On' : 'Off') : '$value');
    }
    switch (row['kind']) {
      case 'bool':
        return SwitchRow(label: label, help: help, value: value == true, onChanged: (v) => d.set(key, v));
      case 'choice':
        return ChoiceRow<Object>(label: label, help: help,
            choices: [for (final c in row['choices'] as List) Choice<Object>(c as Object, '$c', AppIcons.dot)],
            value: value as Object, onChanged: (v) => d.set(key, v));
      case 'int':
      case 'float':
        return TextRow(label: label, help: help, number: true, short: true, value: '$value',
            check: (t) => checkNumber(row, t),
            onSave: (t) => d.set(key, row['kind'] == 'int' ? int.parse(t) : double.parse(t)));
      case 'list':
        final words = value is List && value.every((v) => v is String);
        return words
            ? WordsRow(label: label, help: help, words: [for (final v in value) '$v'], onChanged: (l) => d.set(key, l))
            : ReadOnlyRow(label: label, value: '${(value as List?)?.length ?? 0} items', why: 'Edit it at the PC');
      default:
        return TextRow(label: label, help: help, value: '${value ?? ''}', onSave: (t) => d.set(key, t));
    }
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final bySection = <String, List<Map<String, dynamic>>>{};
    for (final row in d.schema) {
      bySection.putIfAbsent(row['section'] as String, () => []).add(row);
    }
    if (bySection.isEmpty) {
      return Group('Advanced', [Text(named('Not loaded: the PC is not reachable right now.'),
          style: TextStyle(fontSize: 13, color: look.ink3))]);
    }
    return Column(children: [
      for (final section in bySection.entries)
        Group('${section.key[0].toUpperCase()}${section.key.substring(1)}', [
          for (final row in section.value) _row(row),
        ]),
    ]);
  }
}
