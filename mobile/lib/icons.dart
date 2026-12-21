/// The app's one icon family (D207): Lucide line icons at weight 300 (a 1.55 stroke, rounded ends), named here by
/// what they mean, so every screen draws from the same set and none ever mixes in Material icons
/// (test/icons_test.dart fails if a Material icon appears anywhere in lib/).
///
///   Icon(AppIcons.bell, size: 20, color: look.knobInk)
///   fileKindOf('report.pdf', folder: false)   -> FileKind.pdf; fileIcon / fileTint give its icon and colour
///   kindTint(inboxItem, look), kindIcon(inboxItem)   -> the inbox row's colour and icon
///
/// The kind colours are the one table of colours outside theme.dart's tokens (the redesign's tinted tiles); a tile
/// draws its tint at 16 % behind the icon in the full tint ([tintTile]).
library;

import 'package:lucide_icons_flutter/lucide_icons_300.dart';
import 'package:material_ui/material_ui.dart';

import 'theme.dart';

/// Every icon the app uses, one name per meaning.
abstract final class AppIcons {
  // ---------- the frame ----------
  static const home = LucideIcons300.house;
  static const chat = LucideIcons300.messageSquare;
  static const pc = LucideIcons300.monitor;
  static const folder = LucideIcons300.folder;
  static const folderOpen = LucideIcons300.folderOpen;
  static const mic = LucideIcons300.mic;
  static const micOff = LucideIcons300.micOff;
  static const settings = LucideIcons300.settings;
  static const bell = LucideIcons300.bell;
  static const sun = LucideIcons300.sun;
  static const moon = LucideIcons300.moon;
  static const followPhone = LucideIcons300.sunMoon;

  // ---------- media and sound ----------
  static const play = LucideIcons300.play;
  static const pause = LucideIcons300.pause;
  static const playCircle = LucideIcons300.circlePlay;
  static const previous = LucideIcons300.skipBack;
  static const next = LucideIcons300.skipForward;
  static const volume = LucideIcons300.volume2;
  static const volumeDown = LucideIcons300.volume1;
  static const volumeOff = LucideIcons300.volumeX;
  static const music = LucideIcons300.music;
  static const voice = LucideIcons300.speech;
  static const ear = LucideIcons300.ear;

  // ---------- the PC ----------
  static const lock = LucideIcons300.lock;
  static const unlock = LucideIcons300.lockOpen;
  static const noLock = LucideIcons300.coffee; // "stay awake": No-lock (D188)
  static const sleep = LucideIcons300.moon;
  static const screenshot = LucideIcons300.scan;
  static const cpu = LucideIcons300.cpu;
  static const bolt = LucideIcons300.zap;
  static const speed = LucideIcons300.gauge;
  static const devices = LucideIcons300.monitorSmartphone;
  static const phone = LucideIcons300.smartphone;
  static const work = LucideIcons300.briefcase;
  static const agent = LucideIcons300.terminal;

  // ---------- actions ----------
  static const send = LucideIcons300.arrowUp;
  static const sendPlane = LucideIcons300.send;
  static const stop = LucideIcons300.square;
  static const more = LucideIcons300.ellipsis;
  static const upload = LucideIcons300.upload;
  static const download = LucideIcons300.download;
  static const share = LucideIcons300.share2;
  static const trash = LucideIcons300.trash2;
  static const copy = LucideIcons300.copy;
  static const undo = LucideIcons300.undo2;
  static const retry = LucideIcons300.rotateCcw;
  static const refresh = LucideIcons300.refreshCw;
  static const plus = LucideIcons300.plus;
  static const close = LucideIcons300.x;
  static const check = LucideIcons300.check;
  static const done = LucideIcons300.circleCheck;
  static const edit = LucideIcons300.notebookPen;
  static const unlink = LucideIcons300.unlink;
  static const block = LucideIcons300.ban;
  static const qr = LucideIcons300.qrCode;
  static const fingerprint = LucideIcons300.fingerprint;

  // ---------- arrows ----------
  static const up = LucideIcons300.arrowUp;
  static const down = LucideIcons300.arrowDown;
  static const arrowLeft = LucideIcons300.arrowLeft;
  static const arrowRight = LucideIcons300.arrowRight;
  static const left = LucideIcons300.chevronLeft;
  static const right = LucideIcons300.chevronRight;
  static const chevronDown = LucideIcons300.chevronDown; // a dropdown's caret (DropdownRow)

  // ---------- things and states ----------
  static const question = LucideIcons300.circleHelp;
  static const alarm = LucideIcons300.alarmClock;
  static const timer = LucideIcons300.timer;
  static const timerOff = LucideIcons300.timerOff;
  static const clock = LucideIcons300.clock;
  static const hourglass = LucideIcons300.hourglass;
  static const calendar = LucideIcons300.calendar;
  static const notes = LucideIcons300.notepadText;
  static const announce = LucideIcons300.megaphone;
  static const file = LucideIcons300.file;
  static const fileText = LucideIcons300.fileText;
  static const fileCode = LucideIcons300.fileCode;
  static const image = LucideIcons300.image;
  static const eye = LucideIcons300.eye;
  static const tune = LucideIcons300.slidersHorizontal;
  static const people = LucideIcons300.users; // WhatsApp's Groups section (D339)
  static const language = LucideIcons300.languages;
  static const shield = LucideIcons300.shield;
  static const brain = LucideIcons300.brain;
  static const hand = LucideIcons300.hand;
  static const face = LucideIcons300.smile;
  static const pet = LucideIcons300.pawPrint;
  static const cloud = LucideIcons300.cloud;
  static const keyboard = LucideIcons300.keyboard;
  static const sizeSmall = LucideIcons300.minimize2;
  static const sizeMedium = LucideIcons300.squareDashed;
  static const sizeLarge = LucideIcons300.maximize2;
  static const dot = LucideIcons300.circleDot; // a choice or button with no icon of its own
}

// ---------- files ----------

/// What kind of thing a file list row is (its tile's icon and colour).
enum FileKind { folder, document, code, pdf, picture, other }

const _pictures = {'png', 'jpg', 'jpeg', 'gif', 'webp', 'heic', 'svg', 'bmp'};
const _code = {'py', 'dart', 'js', 'ts', 'sh', 'json', 'yaml', 'yml', 'html', 'css', 'c', 'cpp', 'h', 'rs', 'go',
  'java', 'kt', 'vue', 'toml'};
const _documents = {'md', 'txt', 'doc', 'docx', 'odt', 'rtf', 'csv', 'xls', 'xlsx', 'ppt', 'pptx'};

/// A row's kind from its name ("report.PDF" -> pdf); a folder is always a folder.
FileKind fileKindOf(String name, {required bool folder}) {
  if (folder) return FileKind.folder;
  final dot = name.lastIndexOf('.');
  if (dot <= 0) return FileKind.other; // "Makefile", ".bashrc"
  final ext = name.substring(dot + 1).toLowerCase();
  if (ext == 'pdf') return FileKind.pdf;
  if (_pictures.contains(ext)) return FileKind.picture;
  if (_code.contains(ext)) return FileKind.code;
  if (_documents.contains(ext)) return FileKind.document;
  return FileKind.other;
}

/// The icon for a file kind.
IconData fileIcon(FileKind kind) => switch (kind) {
      FileKind.folder => AppIcons.folder,
      FileKind.document => AppIcons.fileText,
      FileKind.code => AppIcons.fileCode,
      FileKind.pdf => AppIcons.fileText,
      FileKind.picture => AppIcons.image,
      FileKind.other => AppIcons.file,
    };

/// The tile colour for a file kind: folders amber, documents blue, code green, PDFs red, pictures violet.
Color fileTint(FileKind kind, Look look) => switch (kind) {
      FileKind.folder => look.amber,
      FileKind.document => look.blue,
      FileKind.code => look.green,
      FileKind.pdf => look.red,
      FileKind.picture => const Color(0xFF7C5CD6),
      FileKind.other => look.ink2, // F251: ink3 was too faint on its tile
    };

// ---------- inbox kinds ----------

/// The colour of an inbox item: a question amber, a coding agent the reactor's colour, a reminder the LED's, a
/// finished task green, a failed one coral, anything else the second text colour (F251: the faintest one left the
/// phone icon of "A new phone is pairing" almost invisible on its dark tile).
Color kindTint(Map<String, dynamic> item, Look look) {
  final kind = '${item['kind']}', title = '${item['title']}';
  if (kind == 'confirm') return look.amber;
  if (title.toLowerCase().contains('agent')) return look.reactor;
  if (kind == 'timer') return look.led;
  if (kind == 'task') return title.contains('failed') ? look.coral : look.green;
  return look.ink2;
}

/// The icon of an inbox item.
IconData kindIcon(Map<String, dynamic> item) {
  final kind = '${item['kind']}', title = '${item['title']}';
  if (kind == 'confirm') return AppIcons.question;
  if (title.toLowerCase().contains('agent')) return AppIcons.agent;
  return switch (kind) {
    'timer' => AppIcons.alarm,
    'task' => title.contains('failed') ? AppIcons.close : AppIcons.done,
    'phone_pairing' => AppIcons.phone,
    'worklimit' => AppIcons.work,
    _ => AppIcons.dot,
  };
}

/// A rounded (or round) tile: the tint at 16 % behind the icon drawn in the full tint.
Widget tintTile(IconData icon, Color tint, {double size = 32, bool round = false}) => Container(
      width: size,
      height: size,
      decoration: BoxDecoration(color: tint.withValues(alpha: 0.16),
          borderRadius: BorderRadius.circular(round ? size / 2 : size * 0.28)),
      child: Icon(icon, size: size * 0.52, color: tint),
    );
