# Keep ONNX Runtime Java classes referenced reflectively by its own native bridge.
-keep class ai.onnxruntime.** { *; }
# Shizuku binder interfaces are accessed through Binder/Stub reflection.
-keep class rikka.shizuku.** { *; }
-keep class moe.shizuku.** { *; }
-keep class com.adeona.app.shizuku.** { *; }
