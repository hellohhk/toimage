package com.sximage.sx_image

import android.Manifest
import android.content.ContentValues
import android.content.pm.PackageManager
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private val galleryPermissionRequestCode = 2401
    private var pendingGallerySave: PendingGallerySave? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            "sx_image/gallery"
        ).setMethodCallHandler { call, result ->
            when (call.method) {
                "saveImageToGallery" -> {
                    val bytes = call.argument<ByteArray>("bytes")
                    val filename = call.argument<String>("filename")
                    val mimeType = call.argument<String>("mimeType") ?: "image/png"

                    if (bytes == null || bytes.isEmpty()) {
                        result.error("EMPTY_IMAGE", "Image data is empty.", null)
                        return@setMethodCallHandler
                    }
                    if (filename.isNullOrBlank()) {
                        result.error("INVALID_FILENAME", "Image filename is empty.", null)
                        return@setMethodCallHandler
                    }

                    saveImageToGalleryWithPermission(bytes, filename, mimeType, result)
                }
                else -> result.notImplemented()
            }
        }
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode != galleryPermissionRequestCode) return

        val pending = pendingGallerySave ?: return
        pendingGallerySave = null

        val granted = grantResults.isNotEmpty() &&
            grantResults[0] == PackageManager.PERMISSION_GRANTED
        if (granted) {
            saveImageToGalleryWithoutPermissionPrompt(
                pending.bytes,
                pending.filename,
                pending.mimeType,
                pending.result
            )
        } else {
            pending.result.error(
                "PERMISSION_DENIED",
                "Storage permission is required to save images.",
                null
            )
        }
    }

    private fun saveImageToGalleryWithPermission(
        bytes: ByteArray,
        filename: String,
        mimeType: String,
        result: MethodChannel.Result
    ) {
        if (needsLegacyStoragePermission() &&
            checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            if (pendingGallerySave != null) {
                result.error("SAVE_IN_PROGRESS", "Another image is being saved.", null)
                return
            }
            pendingGallerySave = PendingGallerySave(bytes, filename, mimeType, result)
            requestPermissions(
                arrayOf(Manifest.permission.WRITE_EXTERNAL_STORAGE),
                galleryPermissionRequestCode
            )
            return
        }

        saveImageToGalleryWithoutPermissionPrompt(bytes, filename, mimeType, result)
    }

    private fun saveImageToGalleryWithoutPermissionPrompt(
        bytes: ByteArray,
        filename: String,
        mimeType: String,
        result: MethodChannel.Result
    ) {
        try {
            val uri = saveImageToGallery(bytes, filename, mimeType)
            if (uri == null) {
                result.error("SAVE_FAILED", "Failed to create gallery image.", null)
            } else {
                result.success(uri.toString())
            }
        } catch (error: Exception) {
            result.error("SAVE_FAILED", error.message ?: "Failed to save image.", null)
        }
    }

    private fun needsLegacyStoragePermission(): Boolean {
        return Build.VERSION.SDK_INT in Build.VERSION_CODES.M..Build.VERSION_CODES.P
    }

    private fun saveImageToGallery(
        bytes: ByteArray,
        filename: String,
        mimeType: String
    ): android.net.Uri? {
        val resolver = applicationContext.contentResolver
        val values = ContentValues().apply {
            put(MediaStore.Images.Media.DISPLAY_NAME, filename)
            put(MediaStore.Images.Media.MIME_TYPE, mimeType)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                put(
                    MediaStore.Images.Media.RELATIVE_PATH,
                    Environment.DIRECTORY_PICTURES + "/SX Image"
                )
                put(MediaStore.Images.Media.IS_PENDING, 1)
            }
        }

        val collection = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
        } else {
            MediaStore.Images.Media.EXTERNAL_CONTENT_URI
        }

        val uri = resolver.insert(collection, values) ?: return null
        try {
            resolver.openOutputStream(uri)?.use { output ->
                output.write(bytes)
            } ?: throw IllegalStateException("Cannot open gallery output stream.")

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                values.clear()
                values.put(MediaStore.Images.Media.IS_PENDING, 0)
                resolver.update(uri, values, null, null)
            }
            return uri
        } catch (error: Exception) {
            resolver.delete(uri, null, null)
            throw error
        }
    }

    private data class PendingGallerySave(
        val bytes: ByteArray,
        val filename: String,
        val mimeType: String,
        val result: MethodChannel.Result
    )
}
