package cn.alterego.companion;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ContentResolver;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Process;
import android.provider.DocumentsContract;
import android.provider.OpenableColumns;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.webkit.ConsoleMessage;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebStorage;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.TextView;
import android.widget.Toast;
import android.window.OnBackInvokedDispatcher;

import java.io.ByteArrayInputStream;
import java.util.Collections;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Android companion for a trusted, user-paired USB session. No external intents, URLs or JS bridge. */
public final class CompanionActivity extends Activity {
    private static final int PICK = 10;
    private static final int RECORD = 11;

    private final ExecutorService metadata = Executors.newSingleThreadExecutor();
    private FrameLayout root;
    private FrameLayout surface;
    private View status;
    private TextView title;
    private TextView caption;
    private View loading;
    private View retry;
    private WebView browser;
    private boolean failing;
    private boolean active;
    private boolean waitingForGrant;
    private boolean fileInFlight;
    private ValueCallback<Uri[]> selection;
    private boolean imageOnly;
    private PermissionRequest recording;
    private AlertDialog ask;
    private final Runnable timeout = () -> {
        if (browser != null && status.isShown()) showFailure(false);
    };

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        setContentView(R.layout.home);
        root = findViewById(R.id.root);
        surface = findViewById(R.id.surface);
        status = findViewById(R.id.status);
        title = findViewById(R.id.title);
        caption = findViewById(R.id.caption);
        loading = findViewById(R.id.loading);
        retry = findViewById(R.id.retry);

        if (Build.VERSION.SDK_INT >= 30) setupInsets();
        if (Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::back);
        }
        retry.setOnClickListener(v -> connect());
        connect();
    }

    @SuppressWarnings("deprecation")
    private void setupInsets() {
        getWindow().setDecorFitsSystemWindows(false);
        root.setOnApplyWindowInsetsListener((v, all) -> {
            Insets used = all.getInsets(WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
            v.setPadding(used.left, used.top, used.right, used.bottom);
            return WindowInsets.CONSUMED;
        });
        root.requestApplyInsets();
    }

    private void connect() {
        releaseView(true);
        failing = false;
        title.setText(R.string.joining);
        caption.setText(R.string.waiting);
        retry.setVisibility(View.GONE);
        loading.setVisibility(View.VISIBLE);
        status.setVisibility(View.VISIBLE);
        try {
            WebView.setWebContentsDebuggingEnabled(false);
            WebView next = new WebView(this);
            browser = next;
            configure(next);
            next.setVisibility(View.INVISIBLE);
            surface.addView(next, new FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
            // A fresh launch requires pairing, even if Android previously killed
            // the process without invoking onDestroy().
            WebStorage.getInstance().deleteAllData();
            CookieManager.getInstance().removeAllCookies(removed -> {
                if (next == browser && !failing && !isFinishing()) next.loadUrl(LocalPolicy.PAIR);
            });
            root.postDelayed(timeout, 20000L);
        } catch (RuntimeException unavailable) {
            showFailure(true);
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    @SuppressWarnings("deprecation")
    private void configure(WebView view) {
        view.setBackgroundColor(getColor(R.color.paper));
        view.setSaveEnabled(false);
        view.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        if (Build.VERSION.SDK_INT >= 29) {
            view.setImportantForContentCapture(View.IMPORTANT_FOR_CONTENT_CAPTURE_NO_EXCLUDE_DESCENDANTS);
        }
        WebSettings settings = view.getSettings();
        settings.setJavaScriptEnabled(true);  // React, WebGL, client-side state.
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setAllowFileAccessFromFileURLs(false);
        settings.setAllowUniversalAccessFromFileURLs(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setGeolocationEnabled(false);
        settings.setSupportMultipleWindows(true); // with no onCreateWindow implementation: deny popups
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        settings.setSaveFormData(false);
        settings.setMediaPlaybackRequiresUserGesture(true);
        settings.setUseWideViewPort(true);
        settings.setSafeBrowsingEnabled(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(view, false);
        view.setWebViewClient(new LocalOnly());
        view.setWebChromeClient(new Chrome());
        view.setDownloadListener((url, ua, disposition, mime, length) -> hint(R.string.export));
    }

    private boolean workbench() {
        return browser != null && !failing && !isFinishing()
                && LocalPolicy.isWorkbench(browser.getUrl());
    }

    private void hint(int text) {
        Toast.makeText(this, text, Toast.LENGTH_SHORT).show();
    }

    private void showFailure(boolean render) {
        failing = true;
        root.removeCallbacks(timeout);
        if (browser != null) {
            browser.stopLoading();
            browser.setVisibility(View.INVISIBLE);
        }
        cancelMic();
        finishPicking(null);
        title.setText(render ? R.string.no_render : R.string.offline);
        caption.setText(render ? R.string.restore_help : R.string.connect_help);
        loading.setVisibility(View.GONE);
        retry.setVisibility(View.VISIBLE);
        status.setVisibility(View.VISIBLE);
    }

    private final class LocalOnly extends WebViewClient {
        @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            if (view == browser && request.isForMainFrame()
                    && LocalPolicy.isPage(request.getUrl().toString())) return false;
            if (request.isForMainFrame()) hint(R.string.blocked);
            return true;
        }

        @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
            // Runs off the main thread. Do not touch view state here.
            String url = req.getUrl().toString();
            String verb = req.getMethod();
            if ((req.isForMainFrame() ? LocalPolicy.isPage(url) : LocalPolicy.belongs(url))
                    && ("GET".equals(verb) || "POST".equals(verb) || "HEAD".equals(verb))) return null;
            return new WebResourceResponse("text/plain", "utf-8", 403, "Blocked",
                    Collections.singletonMap("Cache-Control", "no-store"), new ByteArrayInputStream(new byte[0]));
        }

        @Override public void onPageStarted(WebView view, String url, Bitmap icon) {
            if (view != browser || failing) return;
            cancelMic();
            finishPicking(null);
            if (!LocalPolicy.isPage(url)) showFailure(false);
        }

        @Override public void onPageCommitVisible(WebView view, String url) {
            if (view != browser || failing || !LocalPolicy.isPage(url)) return;
            root.removeCallbacks(timeout);
            status.setVisibility(View.GONE);
            view.setVisibility(View.VISIBLE);
        }

        @Override public void onPageFinished(WebView view, String url) {
            if (view != browser || failing || !LocalPolicy.isPage(url)) return;
            // Some older WebViews defer onPageCommitVisible while invisible.
            if (status.getVisibility() == View.VISIBLE) onPageCommitVisible(view, url);
        }

        @Override public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError error) {
            if (view == browser && !failing && req.isForMainFrame()) showFailure(false);
        }

        @Override public void onReceivedHttpError(WebView view, WebResourceRequest req, WebResourceResponse res) {
            if (view == browser && !failing && req.isForMainFrame()) showFailure(false);
        }

        @Override public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail details) {
            if (view == browser) {
                releaseView(false);
                showFailure(true);
            }
            return true;
        }
    }

    private final class Chrome extends WebChromeClient {
        @Override public boolean onConsoleMessage(ConsoleMessage message) {
            // Keep user text and connection information out of Android logs.
            return true;
        }

        @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                                   FileChooserParams params) {
            if (view != browser || !workbench() || fileInFlight || selection != null
                    || params.getMode() != FileChooserParams.MODE_OPEN) return false;
            selection = callback;
            imageOnly = LocalPolicy.imageOnly(params.getAcceptTypes());
            Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE)
                    .setType(imageOnly ? "image/*" : "*/*")
                    .putExtra(Intent.EXTRA_LOCAL_ONLY, true)
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            try {
                fileInFlight = true;
                startActivityForResult(picker, PICK);
            } catch (RuntimeException unavailable) {
                fileInFlight = false;
                finishPicking(null);
                hint(R.string.read_failed);
            }
            return true;
        }

        @Override public void onPermissionRequest(PermissionRequest req) {
            String[] list = req.getResources();
            if (!active || !workbench() || recording != null || waitingForGrant
                    || !LocalPolicy.belongs(req.getOrigin().toString()) || list.length != 1
                    || !PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(list[0])) {
                req.deny();
                return;
            }
            recording = req;
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                waitingForGrant = true;
                requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, RECORD);
            } else {
                // OS permission can persist. The user still approves each new request.
                ask = new AlertDialog.Builder(CompanionActivity.this)
                        .setTitle(R.string.mic_title).setMessage(R.string.mic_explain)
                        .setPositiveButton(R.string.allow_mic, (dialog, which) -> approveMic())
                        .setNegativeButton(R.string.decline_mic, (dialog, which) -> cancelMic())
                        .setOnCancelListener(dialog -> cancelMic()).show();
            }
        }

        @Override public void onPermissionRequestCanceled(PermissionRequest req) {
            if (recording == req) {
                recording = null;
                closeAlert();
            }
        }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != PICK) return;
        fileInFlight = false;
        final ValueCallback<Uri[]> target = selection;
        if (target == null) return;
        final Uri candidate = singleSelection(data);
        if (result != RESULT_OK || candidate == null) {
            finishPicking(null);
            return;
        }
        final boolean onlyPhotos = imageOnly;
        metadata.execute(() -> {
            boolean ok = validDocument(candidate, onlyPhotos);
            runOnUiThread(() -> {
                if (selection != target) return;
                if (ok && workbench()) finishPicking(new Uri[]{candidate});
                else {
                    finishPicking(null);
                    hint(R.string.read_failed);
                }
            });
        });
    }

    private static Uri singleSelection(Intent data) {
        if (data == null) return null;
        Uri direct = data.getData();
        ClipData clip = data.getClipData();
        if (clip == null) return direct;
        if (clip.getItemCount() != 1) return null;
        Uri item = clip.getItemAt(0).getUri();
        return direct == null || direct.equals(item) ? item : null;
    }

    private boolean validDocument(Uri uri, boolean onlyPhotos) {
        // Reject arbitrary file paths. Only a temporary read grant from the
        // system picker for a single document may pass to the HTML file input.
        try {
            if (!ContentResolver.SCHEME_CONTENT.equals(uri.getScheme())
                    || uri.getAuthority() == null || !DocumentsContract.isDocumentUri(this, uri)
                    || checkUriPermission(uri, Process.myPid(), Process.myUid(),
                        Intent.FLAG_GRANT_READ_URI_PERMISSION) != PackageManager.PERMISSION_GRANTED) return false;
            String[] cols = {OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE};
            try (Cursor c = getContentResolver().query(uri, cols, null, null, null)) {
                return c != null && c.moveToFirst() && !c.isNull(1)
                        && LocalPolicy.accepted(c.getString(0), c.getLong(1), onlyPhotos);
            }
        } catch (RuntimeException invalid) {
            return false;
        }
    }

    private void finishPicking(Uri[] files) {
        ValueCallback<Uri[]> result = selection;
        selection = null;
        if (result != null) result.onReceiveValue(files);
    }

    @Override public void onRequestPermissionsResult(int req, String[] names, int[] grants) {
        super.onRequestPermissionsResult(req, names, grants);
        if (req != RECORD) return;
        waitingForGrant = false;
        if (grants.length == 1 && grants[0] == PackageManager.PERMISSION_GRANTED) {
            approveMic();
        } else {
            cancelMic();
            hint(R.string.no_mic);
        }
    }

    private void approveMic() {
        PermissionRequest req = recording;
        recording = null;
        closeAlert();
        if (req == null) return;
        if (workbench() && checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                == PackageManager.PERMISSION_GRANTED) {
            req.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
        } else req.deny();
    }

    private void closeAlert() {
        if (ask != null) {
            ask.dismiss();
            ask = null;
        }
    }

    private void cancelMic() {
        PermissionRequest req = recording;
        recording = null;
        closeAlert();
        if (req != null) req.deny();
    }

    @SuppressWarnings("deprecation")
    @Override public void onBackPressed() {
        back();
    }

    private void back() {
        if (!failing && browser != null && browser.canGoBack()) browser.goBack();
        else finishAndRemoveTask();
    }

    @Override protected void onResume() {
        super.onResume();
        active = true;
        if (browser != null) browser.onResume();
    }

    @Override protected void onStop() {
        active = false;
        cancelMic();
        if (browser != null) browser.onPause();
        super.onStop();
    }

    private void releaseView(boolean alive) {
        root.removeCallbacks(timeout);
        WebView previous = browser;
        browser = null;
        if (alive) {
            cancelMic();
            finishPicking(null);
        } else {
            recording = null;
            selection = null;
            closeAlert();
        }
        if (previous == null) return;
        surface.removeView(previous);
        if (alive) {
            previous.stopLoading();
            previous.clearHistory();
            previous.clearCache(true);
        }
        previous.destroy();
    }

    @Override protected void onDestroy() {
        releaseView(true);
        metadata.shutdownNow();
        if (isFinishing() && WebView.getCurrentWebViewPackage() != null) {
            CookieManager.getInstance().removeAllCookies(null);
            WebStorage.getInstance().deleteAllData();
        }
        super.onDestroy();
    }
}
