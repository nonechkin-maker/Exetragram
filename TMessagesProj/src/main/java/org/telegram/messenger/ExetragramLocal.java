package org.telegram.messenger;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.SystemClock;
import android.text.TextUtils;
import android.util.Log;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Local economy for Exetragram only (premium/stars on your VPS).
 * Official Telegram servers are never modified.
 */
public final class ExetragramLocal {

    private static final String TAG = "ExetragramLocal";
    private static final String PREFS = "exetragram_local";
    private static final AtomicBoolean syncing = new AtomicBoolean(false);
    private static volatile long lastSyncAt;

    private ExetragramLocal() {}

    public static boolean isEnabled() {
        return BuildVars.USE_LOCAL_ECONOMY && !TextUtils.isEmpty(BuildVars.LOCAL_API_URL);
    }

    public static boolean isLocalPremium() {
        if (!isEnabled()) {
            return false;
        }
        SharedPreferences p = prefs();
        if (p == null) {
            return false;
        }
        if (!p.getBoolean("is_premium", false)) {
            return false;
        }
        long until = p.getLong("premium_until", 0);
        return until == 0 || until > (System.currentTimeMillis() / 1000L);
    }

    public static int getLocalStars() {
        if (!isEnabled()) {
            return 0;
        }
        SharedPreferences p = prefs();
        return p != null ? p.getInt("stars", 0) : 0;
    }

    public static void syncCurrentUserAsync(int account) {
        if (!isEnabled()) {
            return;
        }
        if (ApplicationLoader.applicationContext == null) {
            return;
        }
        UserConfig cfg = UserConfig.getInstance(account);
        if (cfg == null || !cfg.isClientActivated() || cfg.getCurrentUser() == null) {
            return;
        }
        final long userId = cfg.getCurrentUser().id;
        final String username = cfg.getCurrentUser().username;
        final String firstName = cfg.getCurrentUser().first_name;
        Utilities.globalQueue.postRunnable(() -> syncUser(userId, username, firstName));
    }

    public static void syncAllAccountsAsync() {
        if (!isEnabled()) {
            return;
        }
        for (int a = 0; a < UserConfig.MAX_ACCOUNT_COUNT; a++) {
            syncCurrentUserAsync(a);
        }
    }

    private static void syncUser(long userId, String username, String firstName) {
        if (!syncing.compareAndSet(false, true)) {
            return;
        }
        try {
            if (SystemClock.elapsedRealtime() - lastSyncAt < 5000) {
                return;
            }
            JSONObject body = new JSONObject();
            body.put("telegram_user_id", userId);
            if (!TextUtils.isEmpty(username)) {
                body.put("username", username);
            }
            if (!TextUtils.isEmpty(firstName)) {
                body.put("first_name", firstName);
            }
            String response = httpJson("POST", "/api/sync", body.toString());
            if (response != null) {
                applyResponse(response);
                lastSyncAt = SystemClock.elapsedRealtime();
            }
        } catch (Exception e) {
            Log.e(TAG, "sync failed", e);
        } finally {
            syncing.set(false);
        }
    }

    private static void applyResponse(String response) throws Exception {
        JSONObject json = new JSONObject(response);
        SharedPreferences p = prefs();
        if (p == null) {
            return;
        }
        p.edit()
                .putBoolean("is_premium", json.optBoolean("is_premium", false))
                .putLong("premium_until", json.optLong("premium_until", 0))
                .putInt("stars", json.optInt("stars", 0))
                .putLong("user_id", json.optLong("telegram_user_id", 0))
                .putLong("synced_at", System.currentTimeMillis())
                .apply();
        AndroidUtilities.runOnUIThread(() -> {
            NotificationCenter.getGlobalInstance().postNotificationName(NotificationCenter.premiumPromoUpdated);
            for (int a = 0; a < UserConfig.MAX_ACCOUNT_COUNT; a++) {
                NotificationCenter.getInstance(a).postNotificationName(NotificationCenter.currentUserPremiumStatusChanged);
            }
        });
    }

    private static String httpJson(String method, String path, String jsonBody) throws Exception {
        String base = BuildVars.LOCAL_API_URL;
        if (base.endsWith("/")) {
            base = base.substring(0, base.length() - 1);
        }
        URL url = new URL(base + path);
        HttpURLConnection conn = (HttpURLConnection) url.openConnection();
        conn.setConnectTimeout(8000);
        conn.setReadTimeout(8000);
        conn.setRequestMethod(method);
        conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
        conn.setRequestProperty("X-Api-Secret", BuildVars.LOCAL_API_SECRET != null ? BuildVars.LOCAL_API_SECRET : "");
        if (jsonBody != null) {
            conn.setDoOutput(true);
            byte[] bytes = jsonBody.getBytes(StandardCharsets.UTF_8);
            try (OutputStream os = conn.getOutputStream()) {
                os.write(bytes);
            }
        }
        int code = conn.getResponseCode();
        BufferedReader reader = new BufferedReader(new InputStreamReader(
                code >= 200 && code < 300 ? conn.getInputStream() : conn.getErrorStream(),
                StandardCharsets.UTF_8));
        StringBuilder sb = new StringBuilder();
        String line;
        while ((line = reader.readLine()) != null) {
            sb.append(line);
        }
        reader.close();
        conn.disconnect();
        if (code < 200 || code >= 300) {
            Log.e(TAG, "HTTP " + code + ": " + sb);
            return null;
        }
        return sb.toString();
    }

    private static SharedPreferences prefs() {
        if (ApplicationLoader.applicationContext == null) {
            return null;
        }
        return ApplicationLoader.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }
}
