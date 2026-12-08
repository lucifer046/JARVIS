/// The phone video's stand-in for FlutterSecureStorage (usertests/videos): kept in memory, because the sandbox
/// desktop has no keyring and the demo keeps nothing. phone_build.py points the scratch copy's imports here.
class FlutterSecureStorage {
  const FlutterSecureStorage();
  static final _data = <String, String>{};
  Future<String?> read({required String key}) async => _data[key];
  Future<void> write({required String key, required String? value}) async =>
      value == null ? _data.remove(key) : _data[key] = value;
  Future<void> delete({required String key}) async => _data.remove(key);
}
