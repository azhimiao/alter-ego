package cn.alterego.companion;

import java.net.URI;
import java.net.URISyntaxException;
import java.util.Locale;

/** Keep native navigation, document requests and microphone access in one place. */
final class LocalPolicy {
    private LocalPolicy() {}
    static final String HOST = "127.0.0.1:18739";
    static final String ORIGIN = "http://" + HOST;
    static final String PAIR = ORIGIN + "/phone/";

    static boolean belongs(String value) {
        if (value == null) return false;
        try {
            URI candidate = new URI(value);
            return "http".equals(candidate.getScheme())
                    && HOST.equals(candidate.getRawAuthority())
                    && "127.0.0.1".equals(candidate.getHost())
                    && candidate.getPort() == 18739;
        } catch (URISyntaxException ignored) {
            return false;
        }
    }

    // The application is a single document. Visiting a URL is deliberately
    // different from fetching a model, stylesheet, chunk or API response.
    static boolean isPage(String value) {
        if (!belongs(value)) return false;
        String path = URI.create(value).getRawPath();
        return "/".equals(path) || "/phone/".equals(path) || "/phone".equals(path);
    }

    static boolean isWorkbench(String value) {
        return isPage(value) && "/".equals(URI.create(value).getRawPath());
    }

    static boolean imageOnly(String[] types) {
        if (types == null || types.length == 0) return false;
        for (String group : types) {
            if (group == null || group.isEmpty()) return false;
            for (String raw : group.split(",")) {
                String type = raw.trim().toLowerCase(Locale.ROOT);
                if (!type.startsWith("image/") && !imageSuffix(type)) return false;
            }
        }
        return true;
    }

    private static boolean imageSuffix(String ext) {
        switch (ext) {
            case ".jpg": case ".jpeg": case ".png": case ".webp":
            case ".bmp": case ".tiff": case ".tif": return true;
            default: return false;
        }
    }

    static boolean accepted(String name, long size, boolean imagesOnly) {
        if (name == null || name.length() > 255 || name.indexOf('/') >= 0
                || name.indexOf('\\') >= 0 || name.indexOf('\0') >= 0 || size < 1) return false;
        int dot = name.lastIndexOf('.');
        if (dot <= 0) return false;
        String ext = name.substring(dot).toLowerCase(Locale.ROOT);
        if (imageSuffix(ext)) return size <= 20L * 1024 * 1024;
        if (imagesOnly) return false;
        long mib = 1024L * 1024;
        switch (ext) {
            case ".csv": case ".tsv": return size <= 32 * mib;
            case ".json": return size <= 12 * mib;
            case ".xml": case ".zip": return size <= 64 * mib;
            case ".pdf": return size <= 20 * mib;
            default: return false;
        }
    }
}
