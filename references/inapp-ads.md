# Nhóm ads: hành vi quảng cáo trong app

## Tổng quan nhóm

- **SDK xtechads, các thành phần chính**:
  - `BaseAds`: `AdsManager` của app kế thừa class này.
  - `AdGroupUnit.of(placement)`: placement trỏ tới nameSpace trong `ads_config`.
  - `NativeBannerGroupView`: view hiển thị native / banner.
  - `FullscreenAdObserver`: show ad full-screen (inter / app-open / reward).
  - `NativeAdClickNextAction`: tự sang màn kế khi user quay lại sau khi click ad.
- **Remote config (RC)**:
  - `RemoteConfigManager` (xtechcore) tự ghi MỌI key RC vào prefs. App chỉ cần khai `SharedPreferenceProperty("key", default)` trong `SharedPrefs` của mình.
  - Số ghi dạng Long (số thập phân ghi dạng Float). Vì vậy:
    - Property phải khai Long.
    - Khai Int sẽ bị `ClassCastException`, lỗi bị nuốt im lặng, nên luôn trả default.
  - RC dùng cache trước. `AppConfig.minimumFetchIntervalRc` mặc định 3600s, nên giá trị mới thường chỉ có tác dụng ở lần mở app sau.
- **Field `ads_config` hay dùng trong nhóm này**:
  - Cấp namespace: `actionClicked` (`none|tooltip|disable|reload|next_screen|custom`), `reloadWhenResume`, `timeout`.
  - Cấp adunit: `format`, `bannerType`, `autoReloadOnImpression` (ms), `useNativeCollapsible`, `layout`.
  - `configs.bannerReloadTime` / `bannerMinReloadTime`: SDK có parse nhưng không dùng.
- **Quy ước đường dẫn**:
  - A013: tính từ `app/src/main/java/com/example/a013_recovery/`.
  - SDK: tính từ `xTechSDK/xtechads/src/main/java/com/example/xtechads/`.
  - App khác: tính từ thư mục package gốc.
  - Tìm theo symbol (`grep -rn`) và luôn đọc code A013 bản hiện tại.
- **App không dùng SDK** (có `ads/base/BaseAds.kt` riêng): A028, a036, a041.
- **Loading trước ad full-screen** (inter in-app + app resume): mục ngoài sheet, xem § EXT-AD-LOADING ở cuối file.
- **Native pool** (mọi native của app dùng chung 1 pool, mượn ad, POLITE / FORCED): mục ngoài sheet, xem
  § EXT-NATIVE-POOL ở cuối file.

## MO-79 — Toast / notification sau khi click ad (+ RC delay)

- **Yêu cầu**:
  - Click vào BẤT KỲ ad nào thì hiện 1 trong 2 (chọn bằng RC):
    - Toast ngắn, kiểu "you are missing chance…".
    - Notification kéo user quay lại app.
  - Cần thêm RC để chỉnh thời gian delay trước khi hiện.
  - Ước lượng: dev 0.2h, QC 0.5h (QC click mọi vị trí ad đều phải bắn).
- **Nghiệm thu**:
  - Mỗi lần click ad (native / banner / inter / app-open / reward, ở mọi màn) có đúng 1 toast hoặc 1 noti, sau đúng thời gian delay theo RC.
  - Đổi RC `click_ad_action` thì có tác dụng.
  - Không làm hỏng logic click riêng (splash inter, native ở FO).
- **SDK**:
  - Mọi unit (`BannerAdUnit`, `NativeAdUnit`, `InterstitialAdUnit`, `AppOpenAdUnit`, `RewardAdUnit`) khi bị click đều gọi `BaseAds.onAdClicked()`. Hàm này làm 2 việc:
    - `disableAdResumeOnTime()`,
    - `clickedAnyAds?.invoke()`.
  - `clickedAnyAds` là MỘT biến lambda duy nhất: gán sau sẽ đè gán trước.
  - Helper `Context.toast(...)` nằm ở `utils/AppUtils.kt`.
  - SDK không có delay hay RC cho việc này.
- **Chuẩn A013**:
  - `AppNavigation` gán `adsManager.clickedAnyAds` trong `LaunchedEffect(Unit)`. Lambda làm theo thứ tự:
    1. Chuyển click cho `interSplashClickAction.onClicked()` (xem MO-93).
    2. Nếu `prefs.clickAdAction` = `"notification"` thì gọi `notificationManager.setKillAppNotification()`.
    3. Còn lại thì toast `R.string.don_t_forget_your_lose_files`.
  - **Lệch chuẩn**:
    - KHÔNG có RC delay.
    - Nhánh notification dùng lại noti kill-app, nên lượt mở lại app bị log `notification_kill`.
    - a044 / A045 / A47 thì có noti riêng `showClickAdsNotification()` (MO-70).
- **Remote config**:
  - `click_ad_action` (String, mặc định `"toast"`): `"toast"` hoặc `"notification"`.
    - Default `"toast"`: A013, A014, a016, a037, Langofy.
    - Default `"notification"`: a27, a034, a044, A045, A47.
    - a039 không có RC này, luôn bắn noti kill-app.
  - ĐỀ XUẤT, chưa app nào có: `click_ad_action_delay_ms` (Long, mặc định `0`) = thời gian chờ sau khi click mới hiện toast / noti.
- **Placement / tracking**:
  - Chỗ các app khác gán hook (dùng để grep):

    | App | File / symbol |
    |---|---|
    | A014 | `main/AppNavigation.kt` |
    | a016 | `domain/models/nav/AppNavigation.kt` |
    | a27 | `AppNavigation.kt` |
    | a034 | `ui/navigation/AppNavigation.kt` |
    | a037 | `ui/navigation/MainNavigation.kt` |
    | Langofy | `app/ui/MainApp.kt` |
    | a044 | `App.kt` `hookAdClickAction`, đặt ở Application để lambda không giữ Activity |
    | A045 | `ads/AdsEffects.kt` `ClickAdsEffect` |
    | A47 | `ads/AdsEffects.kt` `ClickAdsEffect(backStack)`, chụp back stack vào `clickAdsStack` để mở lại đúng màn |
    | a031 | `utility/CompassApplication.kt` |
    | a033 | `ads/AdsManager.kt`, cờ `anyAdClicked` để khỏi bắn noti kill-app |
    | a041 | `TranslationApplication.kt` |

  - User bấm noti thì log `app_open_from` = `notification_click_ads` (MO-70).
- **Cách làm**:
  1. **Gán hook đúng MỘT chỗ**:
     - Gán `clickedAnyAds` ở Application hoặc root composable.
     - Gom mọi side effect của click vào lambda đó. A013 còn phải gọi `interSplashClickAction.onClicked()`.
     - Đọc `AppNavigation` ở A013, đoạn LaunchedEffect gán `clickedAnyAds`.
  2. **Khai RC**: `click_ad_action` và delay trong `SharedPrefs`. Số thì khai Long.
  3. **Delay**:
     - Hẹn giờ bằng `Handler(Looper.getMainLooper()).postDelayed` hoặc coroutine scope cấp process.
     - KHÔNG dùng scope của composition hay của màn: user đang rời sang trang quảng cáo nên màn có thể đã bị dispose.
     - Delay = 0 thì hiện ngay.
  4. **Nội dung**:
     - Toast: text ngắn, string riêng mỗi app, dịch đủ ngôn ngữ.
     - Notification: dùng builder MO-70, kèm open_from click-ads.
  5. **App XML / non-SDK**: hook đặt ở Application. Nếu app tự viết ads thì gọi hook trong `onAdClicked` của từng loại unit.
- **Bẫy**:
  - Gán `clickedAnyAds` ở chỗ thứ 2 sẽ đè chỗ thứ 1, làm mất logic splash inter và native FO.
  - Lambda giữ `Activity` trong singleton sẽ gây leak và dùng context chết sau recreate. Hãy dùng `applicationContext`.
  - Toast hiện khi app đang ở nền (user đang ở trình duyệt / Play):
    - Toast text vẫn hiện được.
    - Toast custom view bị chặn khi app ở nền từ Android 11. Vì vậy giữ toast dạng text.
  - Nếu thấy 1 click bắn hook nhiều lần, chặn lặp trong khoảng ~1s.
- **QC**:
  - Click từng loại ad ở từng màn: splash, FO, Home, inter, app-open resume.
  - Đổi RC toast ↔ notification.
  - Thử delay 0 và 3000.
  - Bấm noti thì đi Splash (MO-78).
  - Không có toast đôi.

## MO-80 — Banner refresh theo từng network (plugin "banner per buyer")

- **Yêu cầu**:
  - Dùng plugin refresh banner theo ad source (buyer), áp dụng diện rộng.
  - Mặc định: Meta 30s, AdMob 30s, AppLovin 10s, InMobi 20s, buffer 3.
  - MO chỉnh qua RC, ví dụ Meta 10s và AdMob 10s.
  - Bảng key lấy theo ảnh trong sheet (`assets/refs/MO-80-1.jpg`).
- **Nghiệm thu**:
  - Banner tự xoay theo đúng rate của network đang thắng.
  - Đổi RC thì có tác dụng từ lần mở app sau.
  - Không bị refresh chồng 2 lần.
  - App xuống nền thì banner ngừng xoay.
- **SDK**:
  - xtechads CHƯA hỗ trợ.
  - `configs.bannerReloadTime` (20000) và `bannerMinReloadTime` (1) có trong `domain/models/AdsConfig.kt` (`NativeBannerSettings`) nhưng không chỗ nào đọc.
  - Thứ duy nhất đang chạy: `autoReloadOnImpression` khai cho từng adunit (ms). `NativeBannerGroupViewImpl` reload sau khi ad IMPRESSED được N ms, không phân biệt network.
  - App dùng SDK không tự lấy được unit id: `ads_config` đã mã hoá và model bị R8 obfuscate. Muốn làm đúng phải thêm vào SDK.
- **Chuẩn A013**:
  - Không có (sheet ghi a013 = 0).
  - `ads_config` của A013 vẫn khai `bannerReloadTime` nhưng không có tác dụng.
- **Mẫu tham chiếu**:
  - **Plugin Google `googlebannerrefresh`** (Apache 2.0, `Constants.VERSION` 1.7.0):
    - `BannerRefreshView`: thay cho `AdView`. Có `load(AdRequest.Builder)`, `pause()`, `resume()`, `destroy()`.
    - `BannerRefreshConfiguration.Builder`:
      - `setAdsBufferSize`: kẹp 1–10, mặc định 3.
      - `setDefaultRefreshRateInSeconds`: kẹp 5–150, mặc định 120.
      - `setAdSourceRefreshRatesInSeconds(map AdSource.* → giây)`: rate của AdMob network tự áp luôn cho AdMob waterfall.
    - `AdSource`: danh sách id ad source.
    - `BannerManager`: giữ buffer và xoay ad. Tự gắn extra `_noRefresh` vào request để tắt auto-refresh của ad unit.
  - **a036** (non-SDK, đang chạy):
    - `settings.gradle.kts` include `:googlebannerrefresh`.
    - `ads/adunit/banner/view/BannerView.kt` dựng config từ `ads_config` `bannerAds.refresh`. Model là `BannerRefreshConfig` trong `ads/adunit/AdsConfig.kt`, gồm `defaultRate`, `bufferSize`, `rateAdmob`, `rateMeta`, `rateApplovin`, `rateInmobi`.
    - Map source: Meta (+bidding), AppLovin (+bidding), InMobi (+bidding, +exchange).
    - Tự bắn `iaa_*` và `banner_ad_impression` trong listener.
  - **A014** (lịch sử):
    - Commit `5e0b360` (v1.3.2, P2299 "SDK banner per buyer plugin") nối RC `banner_refresh_*`.
    - Commit `5e23b52` (V1.3.4, lúc chuyển sang xtechads) bỏ module khỏi build. Thư mục module vẫn còn trên đĩa nhưng KHÔNG có trong `settings.gradle.kts`.
  - **a018**: sheet ghi đã làm, nhưng repo không có trên máy này.
- **Remote config** (theo ảnh sheet):
  - `banner_refresh_default_rate` (Long, giây, mặc định `30`, kẹp 5–150): rate cho source không có override riêng.
  - `banner_refresh_buffer_size` (Long, mặc định `3`, kẹp 1–10): số ad preload trong buffer.
  - `banner_refresh_rate_admob` (`30`): tự áp cho cả AdMob waterfall.
  - `banner_refresh_rate_meta` (`30`): áp cho cả waterfall và bidding.
  - `banner_refresh_rate_applovin` (`10`).
  - `banner_refresh_rate_inmobi` (`20`).
  - Alias:
    - a036 dùng JSON `bannerAds.refresh.{defaultRate,bufferSize,rateAdmob,rateMeta,rateApplovin,rateInmobi}`. Trong code, rate default đều là 30 và buffer là 3.
    - A014 bản cũ có thêm `banner_refresh_rate_{mintegral,pangle,unity}`, buffer default là 1.
- **Cách làm**:
  1. **App dùng SDK: thêm hỗ trợ vào xtechads** (khuyến nghị, cần chốt với SDK owner):
     - Banner dùng `BannerRefreshView` thay `AdView` khi tính năng được bật.
     - Config lấy từ `configs` của `ads_config` (thay cho key không dùng `bannerReloadTime`), rồi override bằng các RC ở trên.
     - App chỉ cần bump version SDK.
     - Đọc `ads/adunit/banner/BannerAdUnit.kt` và `BannerGroupContent` trong `NativeBannerGroupViewImpl.kt` ở SDK.
  2. **App non-SDK** (A028, a041): làm như a036.
     - Include module.
     - Dựng config trong composable banner.
     - Giữ tracking IAA.
     - Đọc a036 `BannerView`.
  3. **Map đủ biến thể source**: Meta + Meta bidding, AppLovin + bidding, InMobi + bidding + exchange.
  4. **Nối lifecycle**: `pause()` ở onPause, `resume()` ở onResume, `destroy()` khi rời composition.
- **Bẫy**:
  - RC số phải khai Long. A014 bản cũ khai Int nên luôn rơi về default.
  - Plugin đã tắt auto-refresh của ad unit, nên rate cài trên AdMob console không còn tác dụng. Đừng đi tìm lỗi ở console.
  - AdMob console chỉ cho 30–120s, plugin cho 5–150s. Rate dưới 30s cho AdMob (ví dụ 10s theo sheet) là quyết định của MO, cần MO xác nhận về policy.
  - Buffer lớn thì nhiều request hơn, ảnh hưởng match rate và show rate.
- **QC**:
  - Logcat tag `BannerRefresh` thấy banner xoay đúng rate theo từng source.
  - Đổi RC thì lần mở sau áp dụng.
  - App ở nền không có request.
  - Event IAA của banner đủ.

## MO-81 — Inter in-app cả khi bấm back cứng / vuốt back (predictive back)

- **Yêu cầu**: chỗ nào nút back trên UI đang show `inter_inapp`, thì back cứng của máy và cử chỉ vuốt back (cả 2 mép) cũng phải show y như vậy.
- **Nghiệm thu**:
  - Android ≤13 (nút back) và Android 14+ (vuốt) đều show inter (theo interval MO-82), rồi mới về màn trước.
  - Vuốt dở rồi kéo về (huỷ): không có ad, không điều hướng.
  - Màn FO và Home không bị chèn inter sai chỗ.
- **SDK**: Không có helper cho back. Show ad qua `AdGroupUnit.showFullScreen`, app tự bọc thành `showInterInApp`.
- **Chuẩn A013**:
  - `ui/base/AppBackHandler.kt`, composable `GeneralBackHandler(onBack, onPredictiveBack)`:
    - API ≤ 33: bật `BackHandler`, gọi `onBack`.
    - API ≥ 34: bật `PredictiveBackHandler`. Thu progress của gesture; gesture hoàn tất mới gọi `onPredictiveBack`; gesture bị huỷ thì bỏ qua.
  - Mỗi màn tạo 1 lambda back = `adsManager.showInterInApp(context) { pop }`. Lambda này truyền cho CẢ nút back trên header lẫn cả 2 tham số của `GeneralBackHandler`.
    - Gọi trực tiếp: `RecoveredScreen`, `JunkRemoverScreen`, `StorageDetailScreen`, `DetailScreen`.
    - Đi qua state / ViewModel: `ProtectorScreen`, `ScanScreen`, `CropScreen`.
  - `AdsManager.showInterInApp(context, onNext)` gọi `interInApp.showFullScreen`. Mọi nhánh (show được, lỗi, không có ad) đều gọi `onNext`.
  - Manifest A013 không khai `enableOnBackInvokedCallback`.
- **Mẫu khác**:
  - **A045** `ui/properties/GeneralBackHandler.kt`:
    - Chỉ 1 `BackHandler`. Log `button_click` (`device_back`), mặc định chèn inter (`showInterAd`; tắt ở màn FO).
    - Ghi chú trong code: chèn ad ở `NavDisplay.onBack` KHÔNG có tác dụng, vì handler của màn đã nuốt back trước.
  - **A47** `ads/AdsEffects.kt` `InterBackHandler` + `common/utils/DeviceBackHandler.kt` (log `BtnDeviceBack`). Ghi chú: handler của màn đăng ký sau handler của `NavDisplay` nên thắng (dispatcher chạy LIFO).
  - **A049** `ui/properties/GeneralBackHandler.kt`: như A045 (1 `BackHandler`, mặc định chèn inter, `showInterAd = false` ở màn không muốn ad), nhưng log `BtnDeviceBack`.
    - Trước 15/10/2026 chỉ màn Settings để mặc định, nên inter in-app chỉ có ở back cứng màn Settings.
    - Từ 15/10/2026 (sheet Ad script, user chọn làm như A047): màn tính năng + Settings dùng `DetailScreenState` +
      `InterBackHandler` (`ads/AdsEffects.kt`). Back cứng, vuốt và nút back / Home / X trên header đều qua inter. Nút
      Home ở màn kết quả gọi `onRequestHome()` (màn có 2 đích rời: header về Home, back cứng về màn trước).
      TarotDraw đang chọn lá thì back chỉ bỏ chọn, không có ad.
  - App có khai `android:enableOnBackInvokedCallback="true"`: A014, a016, A028, a031, a033, a037, Langofy, a044, A045, A47, A048, A049.
- **Placement / tracking**:
  - Placement `inter_inapp`.
  - Nên log back cứng như 1 nút bấm (`button_click`, `button_name` = `device_back` / `BtnDeviceBack`) để gộp được vào funnel.
    - App mới (A47, A048, A049) dùng `BtnDeviceBack`, theo rule tên nút Btn + PascalCase.
- **Cách làm**:
  1. **1 composable back dùng chung cho cả app**: `BackHandler` cho API ≤33 + `PredictiveBackHandler` cho API ≥34, hoặc chỉ 1 `BackHandler` như A045. Đọc `ui/base/AppBackHandler.kt` ở A013.
  2. **Mỗi màn có inter khi back**: tạo đúng 1 lambda "back có ad", dùng chung cho header back và back handler. Đọc `RecoveredScreen` ở A013 làm mẫu.
  3. **Vị trí handler**: đặt bên trong nội dung của entry (đăng ký sau `NavDisplay`) để chặn trước `NavDisplay.onBack`.
  4. **Fragment / XML** (a033, a041, a031): dùng `onBackPressedDispatcher.addCallback(OnBackPressedCallback)`, gọi cùng hàm show inter.
- **Bẫy**:
  - Gọi `GeneralBackHandler` của A013 mà chỉ truyền `onBack`: ở API 34+ back bị nuốt và không làm gì, vì `onPredictiveBack` = null.
  - Cả handler của màn lẫn `NavDisplay` cùng xử lý thì sẽ pop 2 lần.
  - Hàm show inter gọi `onNext` cả lúc ad hiện lẫn lúc đóng ad thì back cũng pop 2 lần. Chốt 1 lần (xem MO-82).
  - Bấm back liên tục khi ad đang load: show ad / điều hướng bị lặp. Cần cờ "đang xử lý".
  - Không chèn inter ở:
    - Home: back = popup Exit.
    - Splash / FO: có `BackHandler` chặn back.
  - Đang mở dialog / sheet thì back phải đóng dialog trước.
- **QC**:
  - Máy Android 13 (nút back) và Android 14/15 (vuốt mép trái + phải; vuốt dở rồi kéo về).
  - Header back.
  - Còn trong interval: không có ad. Hết interval: có ad.
  - Tắt mạng: back vẫn chạy bình thường.

## MO-82 — Interval inter: preload trước (interval − lead) giây

- **Yêu cầu**:
  - Interval là x giây thì đúng x giây sau lần show trước phải có sẵn ad để show.
  - Muốn vậy, bắt đầu load ở mốc (x − 5) giây, kể cả khi user không chuyển màn.
  - Lý do: đa số app chỉ load khi chuyển màn, nên tới hạn vẫn chưa có ad.
- **Nghiệm thu**:
  - Show inter, rồi đứng yên ở 1 màn: tới mốc (interval − lead) thấy request `inter_inapp`.
  - Trigger sau mốc interval: show ngay.
  - Trigger trước mốc: không show.
  - App ở nền: không có request.
- **SDK**:
  - `domain/preference/AdsSharedPref.kt` có `interval_skip_inter` (20000 ms) và `screen_skip_inter` (3).
  - SDK KHÔNG có scheduler preload.
  - `AdGroupUnit.showFullScreen` không tự kiểm interval.
  - Ad inter hết hạn sau khoảng 1h (`AdUnit.adTtlMs` trừ 5 phút).
- **Chuẩn A013** (`ads/AdsManager.kt`):
  - `lastShowAds`: đóng dấu trong `markShown()`, chạy khi có IMPRESSION của mọi inter (các unit splash và `inter_inapp`, qua `onImpression`).
  - `schedulePreloadInterInApp()`, chạy theo thứ tự:
    1. Huỷ job cũ.
    2. Chờ tới mốc tuyệt đối `lastShowAds + interval_skip_inter − preload_lead_inter`.
    3. Thử load tối đa `PRELOAD_MAX_ATTEMPTS` (3) lần, mỗi lần cách nhau `PRELOAD_RETRY_DELAY` (3s).
    4. Dừng nếu đang show ad, hoặc unit đang LOADING / SUCCESS / TIMEOUT.
  - `loadInterInApp()` chỉ gọi lại schedule.
  - Kích hoạt từ `ui/common/TrackingScreenName.kt`: mỗi lần đổi màn, và chỉ khi màn được phép có inter (`LocalAllowShowInterInApp`, set bằng `entryTag(allowShowInterInApp = true)` trong `AppNavigation`).
  - `showInterInApp` chỉ show khi ad đã load xong. Nghĩa là gate thực tế = "đã có ad hay chưa".
  - `canShowInter` (kiểm `screen_skip_inter` HOẶC interval) có khai nhưng KHÔNG ai dùng.
  - **Lệch chuẩn**:
    - Không kiểm thời gian lúc show. Ad load xong sớm thì có thể show trước mốc vài giây.
    - Chỉ arm lại khi đổi màn.
    - Interval tính từ lúc impression, không phải lúc đóng ad.
- **Mẫu chặt hơn (a044 `ads/AdsManager.kt`)**:
  - `canShowInterInApp`: `elapsedRealtime − lastShowInterstitial ≥ time_interval_inter`.
  - `showInterInApp` là cửa duy nhất. Lỗi hoặc không có ad thì không đóng dấu.
  - `onInterClosed`: đóng dấu, rồi `armInterPreload` (chờ interval − buffer − thời gian đã trôi, rồi `loadOrReload`).
  - `onStop` huỷ timer; `onStart` arm lại.
- **Remote config** (đơn vị lệch nhau giữa các app, kiểm tra kỹ):
  - **Lead / buffer**:
    - `preload_lead_inter` (Long ms, `5000`): A013.
    - `preload_inter_buffer_second` (Long giây, `5`): A014, a016, a034, a044, A045, A47, A048, A049, a041 core/ads. a033 đọc rồi ×1000.
    - `second_preload_inter_buffer` (giây, `5`): a039.
    - `preload_inter_interval` (giây, `5`): a27, a037. a037 dùng làm lead cho cửa sổ cố định 15s / 60s.
  - **Interval**:
    - `interval_skip_inter` (Long ms, `20000`): SDK, A013, a039, a041. A028 dùng `15000`, a036 dùng `20000`.
    - `interval_inter_inapp` (ms): A47 `20000`, A048 `30000`, A049 `20000` (theo sheet Ad script, 15/10/2026), Langofy `30000`.
    - `time_interval_inter` (ms, `20000`): a044.
    - `inter_all_interval` (ms): a033 `15000`, Langofy `45000`.
  - **Điều kiện**:
    - `screen_skip_inter` (số màn): SDK `3`, A028 / a036 `2`.
    - `inter_interval_condition` (`"or"` / `"and"`, a039): cách gộp điều kiện số màn và thời gian.
  - **KHÔNG phải interval inter** (dễ nhầm): `min_ad_interval_alt` (a037, trong JSON `language_config`, ms) và `min_ad_interval_language_alt` (A013) là khoảng reload native ở màn Language Alt.
- **Placement / tracking**:
  - Placement `inter_inapp`. A045 tách thêm `inter_tools`, `inter_compress`…
  - Kiểm tra bằng event `iaa_request` hoặc log của `AdsManager`.
- **Cách làm**:
  1. **1 cửa duy nhất `showInterInApp(activity, onNext)`**:
     - Đủ thời gian (now − lastShow ≥ interval) mới show.
     - Chưa đủ hoặc không có ad thì gọi `onNext` ngay.
     - Loading trước ad (EXT-AD-LOADING, nếu app làm) nằm ngay trong cửa này.
     - Đọc A013 `AdsManager.showInterInApp` và a044 `showInterInApp`.
  2. **Đóng dấu `lastShow`**:
     - Đóng dấu khi ad thật sự hiện. Chốt 1 quy ước: lúc impression hay lúc close.
     - Các ref đang dùng 3 mốc khác nhau, xem đoạn "Ref A047/A048 khác A013" bên dưới (Q28).
     - Dùng cùng 1 loại đồng hồ với chỗ gate.
  3. **Scheduler**:
     - Sau mỗi lần show (và lần đầu vào màn chính) hẹn load ở mốc (interval − lead).
     - App xuống nền thì huỷ; lên lại thì arm lại.
     - Load fail thì retry vài lần.
     - Đọc `AdsManager.schedulePreloadInterInApp` ở A013.
  4. **Arm thêm** ở chỗ đổi màn (như `TrackingScreenName` của A013) cho chắc.
  5. **Khai RC đúng đơn vị**. App dùng giây thì nhân 1000 ở đúng 1 chỗ.
  - **Ref A047/A048 khác A013** (đọc `ads/AdsManager.kt` bản hiện tại):
    - Mốc interval:
      - A013: impression của mọi inter, cả splash (`markShown`).
      - A047: lúc đóng của mọi inter, cả splash (`onInterClosed`, `lastInterClosedAt`).
      - A048, A049: `onAdShow` của riêng `inter_inapp` (`lastInterInAppShownAt`, `elapsedRealtime`). Inter splash không tính, nên inter in-app có thể hiện ngay sau splash nếu đã có ad.
    - Có cổng thời gian lúc show: A047 `canShowInterInApp`, A048 và A049 kiểm trong `showInterInApp`. A013 chỉ xét "đã có ad".
    - Arm:
      - A047: `MainScreen` gọi `startInterPreload`, rồi mỗi lần đóng ad, và `onStart`.
      - A048 `MainScreen` / A049 `HomeScreen`: `LaunchedEffect` chờ `initFinished.first { it }` rồi `loadInterInApp`; sau mỗi lần show xong; và `onStart`. Hàm arm là `armInterInAppPreload`.
      - Chưa show lần nào thì nạp ngay, không chờ.
    - Nền: cả 3 huỷ ở `onStop`. A048, A049 chỉ cancel, giữ job làm dấu "đã từng arm" để `onStart` arm lại; A047 dùng cờ `interPreloadStarted`.
    - Điều hướng: A013, A047, A049 gọi `onNext` lúc ad hiện (màn sau dựng sẵn dưới ad). A048 gọi lúc đóng ad.
    - A048 thêm đếm lượt theo tính năng (`inter_inapp_use_count`, đếm trong RAM theo session), AND với interval.
    - Key: A047 `interval_inter_inapp` (20000), A048 `interval_inter_inapp` (30000), A049 `interval_inter_inapp` (20000) theo sheet Ad script từ 15/10/2026, trước đó đọc `interval_skip_inter` của SDK. Cả 3 dùng `preload_inter_buffer_second` (giây, 5).
    - App đã làm: A049 (10/2026) theo A048.
    - A049 thêm inter `inter_replace_reward` (tên theo A047) cho 4 nút làm lại ở màn kết quả, thay reward (sheet
      Ad script 16/10): nạp lúc bấm sau OvlAdsLoading, dùng chung `interval_inter_inapp`. Lần show này cũng ghi mốc
      interval của inter rời màn, đóng thì hẹn nạp lại `inter_inapp`. Placement mới phải có cả nameSpace + placement
      trên Firebase `ads_config`; thiếu thì nút làm luôn, không có ad.
      - Icon ad trên nút là quyết định riêng của app, không phải luật chung. A049 (user 16/10): chỉ `BtnScanAgain`
        (Palm Analysis, Life Guide) giữ icon ad khi placement bật; Try another match, Draw again, Check another sign
        dùng icon refresh cố định nhưng vẫn chạy inter như cũ.
- **Bẫy**:
  - Nhầm ms và giây: lead của A013 là ms, đa số app khác dùng giây.
  - RC số khai Int thì luôn trả default.
  - Không load khi đang có ad khác hiện (A013 bỏ qua khi `isShowingAds`).
  - Không huỷ timer khi app ở nền thì tốn request thừa.
  - Ad preload để quá 1h sẽ hết hạn, phải load lại.
  - Ad vừa hiện mà user chuyển màn ngay, có thể arm trước khi dấu impression về, nên lần arm đó tính theo mốc cũ. Arm thêm lúc đóng ad để chắc chắn.
  - Arm lúc ad đang hiện hoặc vừa đóng: SDK gọi `onAdClosed` TRƯỚC khi hạ `isShowingAds` (`InterstitialAdUnit.show`, `onAdDismissedFullScreenContent`). Nếu mốc đã qua (lượt nạp đầu lúc ad splash còn trên màn, hoặc user xem ad lâu hơn interval − lead) mà scheduler có guard "đang show ad thì bỏ" (như A013) thì mất lượt nạp. A048, A049 chờ cờ hạ (poll 200ms) rồi mới nạp; A047 không arm khi `isInterShowing`, hạ cờ đó rồi mới arm lúc đóng ad.
  - Chỉ nạp `inter_inapp` sau khi một inter in-app đã đóng thì ad không bao giờ có, `showFullScreen` luôn đi tiếp ngay. Phải có lượt nạp đầu khi vào màn chính (A049, 10/2026).
  - Đừng gate bằng "HOẶC đủ `screen_skip_inter` màn": nhánh này cho show trước mốc, trái nghiệm thu. A013 (`canShowInter` không dùng), A047, A048 đều không gate theo số màn; A049 đã bỏ nhánh này (10/2026).
  - Nối `onNext` vào cả `onAdShow` lẫn `onAdClosed` (vd để arm lúc đóng) thì 1 lần show gọi `onNext` 2 lần: điều hướng hoặc pop đôi. Chốt 1 lần bằng cờ (A049 `runOnce`, A047 `proceed`, A048 `finish`).
- **QC**:
  - Interval 20s, lead 5s: show ad, đứng yên; khoảng giây thứ 15 có request; bấm trigger ở giây 20 thấy ad.
  - Bấm ở giây 10: không có ad.
  - Xuống nền 30s rồi lên lại: không có request trong lúc ở nền.
  - Logcat bản debug: grep `armInterInAppPreload|loadAd: placement=inter_inapp|InterstitialAdUnit.*show:` (A048, A049). A013 thì tìm `arm:` và `fire load` (tag `AdsManager`).
  - Kiểm mốc: show, đóng ad sau vài giây (trước mốc), đứng yên. Request phải ở (mốc bắt đầu tính interval) + (interval − buffer). Mốc này là lúc ad hiện (A013, A048, A049) hoặc lúc đóng ad (A047). So bằng timestamp trong logcat, không so bằng đồng hồ máy tính.
  - Tới mốc mà ad còn đang hiện thì A048, A049 chờ ad đóng mới nạp: request lệch mốc trong ca này không phải lỗi.
  - Kiểm nền: show, đóng, về Home trước mốc, xuống nền qua mốc (khoảng 20s), mở lại. Lúc ở nền không có request; lên lại thì nạp ngay ở `onStart` (A048, A049), trước cả luồng app resume.
  - User đã qua FO, có inter splash (A048, A049): Home dựng ngay dưới ad splash, nhưng request `inter_inapp` đầu chỉ bắn lúc đóng ad splash, vì arm chờ `isShowingAds` hạ. Không phải thiếu request.
  - Home có `LaunchedEffect` arm (A048, A049) nên log arm hiện lại mỗi lần về Home. Không sao: mốc tính tuyệt đối, arm lại không làm lệch.

## MO-93 — Quay về từ ad thì tự sang màn kế (luồng FO)

- **Yêu cầu** (luật chung): ở các màn FO (Splash, Language, Language Alt, Select, Onboard, native full), user click ad rồi quay lại app thì app tự đi tiếp sang màn kế, hoặc làm hành động MO cấu hình. Không bắt user tự đóng ad hay bấm lại.
- **Nghiệm thu**:
  - Click native ở từng màn FO, quay lại: đúng hành động theo RC.
  - Click inter splash, quay lại: đúng `logic_pass_splash`.
- **SDK**:
  - Namespace `actionClicked` trong `ads_config`: `none` | `tooltip` | `disable` | `reload` | `next_screen` | `custom`.
    - `reload` / `disable`: `NativeBannerGroupViewImpl` tự xử lý khi resume.
    - `next_screen`: cần composable `NativeAdClickNextAction(adGroupUnit) { onNext }`. Lúc ON_RESUME nó đọc `AdGroupUnit.isClicked`; khớp action thì gọi `onNext`.
  - `AdGroupUnit.onClicked` / `isClicked` để app tự bắt click.
- **Chuẩn A013**:
  - **Native FO**:
    1. `AdsManager` gán `onClicked` của unit để bật cờ: `clickedLanguage`, `clickedNativeLangAlt`, `clickedNativeOb1/Ob3`, `clickedNativeFsn`…
    2. Màn đọc cờ trong `LifecycleResumeEffect`, tra RC `action_clicked_native_<x>` rồi làm hành động tương ứng (`next_screen` / `finish` / `clear_ads` / `tooltip` / `none`).
    3. Xoá cờ.
    - Key và default của từng màn do nhóm language / onboard / select ghi (MO-39, MO-47, MO-56…60).
  - **Native full preparing**: `ui/base/NativeFullPreparingView.kt` dùng `NativeAdClickNextAction` (namespace `native_preparing` để `next_screen`), đặt SAU `NativeBannerGroupView`.
  - **Inter splash**: `ads/InterSplashClickAction.kt` + RC `logic_pass_splash`:
    - `auto_next`: user quay lại thì đóng AdActivity. App đã điều hướng lúc ad hiện, nên user đứng ngay ở màn kế.
    - `reload`: đóng ad đã click, rồi show unit dự phòng `inter_splash_backup(_high)`, có `AdReloadCover` che.
    - `keep_state`: để nguyên ad.
  - **Native full splash**: `SplashNativeFullContent` đọc `clickedNativeFullSplash` lúc resume; nếu là `auto_next` thì gọi `onNext`.
- **Remote config**:
  - `logic_pass_splash` (String, mặc định `"reload"`; giá trị lạ thì coi như `auto_next`).
  - `action_clicked_native_*` (String, theo từng màn). Default ở A013:
    - `_lang`: `"tooltip"`.
    - `_lang_alt`: `"next_screen"`.
    - `_ob1`: `"next_screen"`.
    - `_ob3`: `"finish"`.
    - `_fsn`: `"next_screen"`.
  - Namespace `actionClicked` trong `ads_config`.
- **Cách làm**:
  1. **Mỗi unit FO bắt click**: dùng `onClicked` để bật cờ, hoặc đọc `AdGroupUnit.isClicked`. Đọc các cờ `clickedNative*` trong `AdsManager` ở A013.
  2. **Màn FO**:
     - `LifecycleResumeEffect` đọc cờ, tra RC.
     - Gọi CHÍNH hàm "Next / Continue" của màn (tôn trọng RC `*_next`).
     - Xoá cờ.
     - Đọc `LanguageAltScreen` / `OnBoardContentNew` ở A013.
  3. **Màn dùng native theo config**: thêm `NativeAdClickNextAction` sau `NativeBannerGroupView`, và set namespace `actionClicked: next_screen`.
  4. **Splash inter**: theo `InterSplashClickAction` + `logic_pass_splash` (chi tiết ở nhóm splash).
- **Bẫy**:
  - ON_RESUME cũng chạy sau dialog xin quyền hay sau khi về từ Settings. Chỉ hành động khi cờ click đang bật.
  - Phải xoá cờ ngay, nếu không sẽ đi tiếp 2 lần.
  - `actionClicked` `reload` / `disable` và `next_screen` loại trừ nhau: SDK xoá `isClicked` khi xử lý reload / disable.
  - Màn cuối Onboard: "next" nghĩa là vào Home / Select theo RC, không phải sang trang kế.
- **QC**:
  - Từng màn FO × từng giá trị RC.
  - Click ad, bấm Home của máy, rồi mở lại app (không qua landing): vẫn đúng hành vi.

## DEV-16 — App open ad khi quay lại app: tối đa 1 lần / 4 giờ (RC)

- **Yêu cầu**: show app-open ad khi user quay lại app từ nền, tối đa 1 lần mỗi 4 tiếng, chỉnh được bằng RC.
- **Nghiệm thu**:
  - Ra / vào app nhiều lần trong 4h: chỉ thấy 1 app-open. Sau 4h: lại thấy.
  - Kill app vẫn giữ mốc thời gian.
  - RC = 0: không giới hạn.
- **SDK** (`ads/base/BaseAds.kt`, luồng app resume):
  - Chỉ chạy ở `onActivityResumed` của Activity implement `AdHostActivity`, và chỉ khi app thực sự đã xuống nền (`ProcessLifecycleOwner` onStop).
  - Bỏ qua khi:
    - `disableAdResumeOneTime` đang bật,
    - `canShowAppResume` = false,
    - đang show ad,
    - `TrackingState.lastScreen` rỗng hoặc nằm trong `screenSkipAdResume`.
  - Sau đó: load placement `app_resume` lúc quay lại (timeout = namespace `timeout`), có callback `showResumeLoading` / `hideResumeLoading`. Xong thì gọi `onAppResumeClosed`.
  - KHÔNG có giới hạn tần suất. `canShowAppResume` là `open` nên app override được.
  - TTL 4h của AppOpen (`AdGroupUnit.adTtlMs`) chỉ là thời hạn cache ad, không phải giới hạn tần suất show.
- **Chuẩn A013**:
  - KHÔNG có giới hạn tần suất.
  - `AdsManager.screenSkipAdResume` gồm: `""`, lock screen, Splash, Setting, LanguageSetting, Webview.
  - Không override `canShowAppResume`.
  - `AppNavigation` vẽ `LoadingAdsView(adsManager.isShowingAdResume)`.
  - Trước mỗi intent mở ra ngoài app đều gọi `AppUtils.needSkipResume()`.
- **Mẫu khác**:
  - a041 (non-SDK) `core/ads/.../base/BaseAds.kt`: `resumeAds.timeInterval` trong `ads_config` (ms, mặc định 15000); `lastResumeShownAt` đóng dấu lúc `onAdOpenShow`.
  - A014 / a031 / a033 / a034 override `canShowAppResume` bằng cờ, không theo thời gian.
- **Remote config**:
  - ĐỀ XUẤT `app_resume_interval_minutes` (Long, mặc định `240`; `0` = không giới hạn).
  - Alias: a041 `resumeAds.timeInterval` (ms, trong `ads_config`).
- **Cách làm**:
  1. **Override `canShowAppResume`** trong `AdsManager` của app:
     - Điều kiện = `super` VÀ (cap = 0 HOẶC now − `lastAppResumeShownMs` ≥ cap × 60000).
     - Đọc `BaseAds` (phần app resume) ở SDK.
  2. **Đóng dấu `lastAppResumeShownMs`** (lưu pref để sống qua kill app) khi app-open THỰC SỰ hiện: gán `appResume.onImpression` trong `AdsManager`, hoặc dùng `onAppResumeClosed`.
  3. **Không đụng splash hay inter khác**: giới hạn này chỉ áp cho resume.
  4. **Loading lúc SDK nạp `app_resume`**: mục riêng EXT-AD-LOADING, không thuộc nghiệm thu DEV-16. Chỉ làm khi user yêu cầu, hoặc app ref đã có.
     - SDK nạp `app_resume` lúc user quay lại rồi mới show, chờ tối đa `timeout` của namespace mà placement `app_resume` trỏ tới.
  - **Ref A047/A048 khác A013**:
    - Cap: A047, A048 override `canShowAppResume` = `true`, A049 không override. Cả 3 chưa có cap.
    - `timeout` của namespace (user chờ nạp lúc quay lại, Q50): A013 `app_resume` 30000, A047 10000, A048 5000, A049 (namespace `resume`) 10000.
    - Loading: A013 không dùng 2 hook, vẽ `LoadingAdsView(isShowingAdResume)` ở `AppNavigation` (cờ này bật tới lúc đóng ad). A047, A048 dùng 2 hook `showResumeLoading` / `hideResumeLoading` (EXT-AD-LOADING).
    - App đã làm: A049 (10/2026) chỉ phần loading và `timeout` theo A047, chưa có cap.
- **Bẫy**:
  - Đóng dấu lúc mới "thử show" thì no-fill cũng ăn mất 4h.
  - Giữ mốc trong RAM thì kill app là mất giới hạn.
  - Dùng `currentTimeMillis` để giữ khoảng 4h qua reboot. Nếu hiệu số < 0 (user chỉnh giờ) thì coi như đã hết hạn chờ.
  - `disableAdResumeOneTime` (quay về từ Settings / share / click ad) vẫn phải được ưu tiên.
  - Sửa `timeout` trong `app/config/ads_config.json` không có tác dụng khi RC `ads_config` đã có giá trị: SDK `AdsConfigProvider` dùng bản RC (trừ bản debug bật `AppConfig.useLocalAdsConfig`). Phải sửa cả bản trên Firebase.
  - Override `onStart` / `onStop` của `BaseAds` (vd huỷ timer MO-82) phải gọi `super`: `BaseAds.onStop` là chỗ SDK đánh dấu app đã xuống nền cho luồng resume.
- **QC**:
  - Set RC = 1 phút để test.
  - Vào / ra app nhiều lần.
  - Kill app khi còn trong cửa sổ giới hạn.
  - RC = 0.
  - App có loading lúc nạp `app_resume`: QC theo EXT-AD-LOADING.

## DEV-21 — Home: collapsible ad, đóng còn mini, quay lại Home lại bung

- **Yêu cầu** (`ScrHomeApp`):
  - Vào Home có collapsible ad.
  - Bấm đóng thì vẫn còn mini banner.
  - Mỗi lần hoàn thành action rồi quay về Home thì lại thấy collapsible bung ra.
- **Nghiệm thu**:
  - Lần đầu vào Home: ad bung.
  - Bấm collapse: còn bản nhỏ.
  - Vào feature, xong, quay lại Home: bung lại (ad mới).
  - User đã mua IAP: không có ad.
- **SDK** (2 cách):
  - **Native collapsible**:
    - Adunit `useNativeCollapsible: true`, layout có nút `btn_collapse` (layout `native_collapse_open_*`).
    - `NativeBannerGroupView(collapsedLayout = …)`:
      - Mặc định là `native_none_media_action_big_filled` (bản mini).
      - `null` = ẩn hẳn khi collapse.
    - Trạng thái collapse lưu bằng `rememberSaveable` theo request id của ad, nên chỉ ad mới mới bung lại.
  - **AdMob collapsible banner**:
    - Adunit `format: banner`, `bannerType: "BANNER_COLLAPSIBLE"`. `BannerAdUnit` gắn extra `collapsible=bottom`.
    - Đóng thì AdMob để lại banner neo.
    - Muốn bung lại thì phải có request mới.
  - Namespace `reloadWhenResume: true`: `NativeBannerGroupViewImpl` load lại ở mỗi lần ON_RESUME / mỗi lần màn compose lại. Chỉ load khi `shouldLoadAd()` đúng (ad hiện tại đã IMPRESSED, chưa có, hoặc hết hạn) và ad chưa bị click.
- **Chuẩn A013**:
  - KHÔNG có.
  - `HomeContentNew` (RC `new_home_screen`, mặc định true) chỉ có native `home_top` / `home_bottom` / `home_rmj`.
  - `HomeContent` cũ có `banner_home` (adaptive).
  - `ads_config` A013 có namespace `banner_home` adaptive, nhưng không có placement.
- **Mẫu**:
  - **a016**: `ui/screen/home/view/HomeContent.kt` (bottomBar) dùng `ads/adunit/common/DualNativeAdsView.kt`:
    - Native nhỏ `nativecollab_home1` nằm dưới.
    - Native collapsible `nativecolab_home` đè lên, `collapsedLayout = null`. Đóng thì lộ bản nhỏ bên dưới.
    - RC `nativeSplashCollapse` (đúng chuỗi key này, mặc định true). False thì dùng `banner_home`.
    - Namespace `nativecolab_home` có `autoReloadOnImpression` 20000.
  - **a27**: `HomeContentNew` bottomBar dùng `collab_home` (`collapsedLayout = null`), RC `show_collab_home`, namespace `reloadWhenResume` true.
  - **A014**: từng có `collab_home` trước v1.3.2 (commit `64580d6` thay bằng banner). Namespace giờ đã tắt.
  - **a031**: có `banner_collapsible` (BANNER_COLLAPSIBLE) nhưng không ở Home.
- **Remote config**:
  - Bật / tắt: a27 `show_collab_home` (Boolean, true), a016 `nativeSplashCollapse` (Boolean, true).
  - Layout và format chỉnh trong `ads_config` (remote).
- **Cách làm**:
  1. **Chốt với MO**:
     - Dùng native collapsible hay AdMob collapsible banner.
     - "Mini" là `collapsedLayout` (với native) hay banner neo (với AdMob).
  2. **`ads_config`**:
     - Thêm namespace + placement cho Home (vd `collab_home`).
     - Adunit `useNativeCollapsible: true` + layout `native_collapse_open_*`, hoặc `bannerType: BANNER_COLLAPSIBLE`.
     - `reloadWhenResume: true`, để mỗi lần về Home có ad mới và ad bung lại.
  3. **Home**:
     - Gắn `NativeBannerGroupView(placement = …, collapsedLayout = …)` vào `bottomBar` của BaseScreen Home, không đè lên CTA.
     - Thêm RC bật/tắt; khi tắt thì rơi về banner thường.
     - Đọc a27 `HomeContentNew` và a016 `DualNativeAdsView`. Ở A013, chỗ gắn là `ui/screen/home/view/HomeContentNew.kt`.
- **Bẫy**:
  - Không reload thì quay lại Home sẽ nhận lại ad cũ cùng trạng thái collapsed đã lưu, nên không bung.
  - `reloadWhenResume` cũng reload mỗi lần app từ nền lên, tức nhiều request hơn. Cân đối với `autoReloadOnImpression`.
  - Namespace `actionClicked` (reload / disable) quyết định hành vi sau khi click.
  - Collapsible có thể đè nội dung cuối list, nhớ chừa padding.
- **QC**:
  - Vào Home; bấm collapse.
  - Vào 1 feature, hoàn tất, về Home: bung lại.
  - Ra nền rồi vào lại.
  - User IAP.
  - Tắt RC.

## EXT-AD-LOADING — Loading trước ad full-screen (inter in-app, app resume) — ngoài sheet

> Không có dòng trong sheet MO nên không có MO-ID. Skill nhận mục này qua prompt ("loading trước inter", "loading
> ads"…). Nguồn: ticket A049 P4713 (ref A048) cho inter, và loading lúc nạp `app_resume` (ref A047). Dòng dán sheet
> MO ghi `EXT-AD-LOADING (ngoài sheet)`.

- **Yêu cầu**:
  - Trước mỗi inter trong app (trừ splash): hiện màn loading "Loading Ad..." trong `time_show_loading_ads`, rồi mới show ad.
  - Không có ad sẵn thì đi tiếp ngay, không hiện loading.
  - Lúc SDK nạp `app_resume` (user quay lại app) cũng hiện loading này, để user không thao tác trên màn rồi bị ad bật đè.
- **Nghiệm thu**:
  - Có ad sẵn: loading hiện khoảng `time_show_loading_ads` rồi ad hiện.
  - Không có ad sẵn: không hiện loading, đi tiếp ngay.
  - Quay lại app lúc SDK nạp `app_resume`: loading hiện tới khi ad hiện, nạp hụt hoặc hết `timeout` của nameSpace.
  - Loading chặn back và chạm; bắn `overlay_show` `OvlAdsLoading`.
- **SDK**:
  - Không có bước loading trước inter đã nạp sẵn: `AdGroupUnit.showFullScreen` show ngay. App tự hiện loading rồi mới gọi.
  - `FullscreenAdObserver` có slot `loading`, nhưng chỉ hiện lúc chưa có ad và đang nạp theo yêu cầu. Ngược nghiệm thu "không có ad sẵn thì đi tiếp ngay".
  - `app_resume`: 2 hook `showResumeLoading` / `hideResumeLoading` của `BaseAds`. SDK tự gọi hide khi ad hiện, khi show lỗi, khi nạp hụt hoặc hết timeout.
- **Chuẩn của mục này = A048** (A013 không có, chỉ có `LoadingAdsView` cho app resume, xem DEV-16):
  - `ads/AdsManager.kt`: `showInterWithLoading`, `adLoadingVariant`, `isAdCoveringScreen`.
  - `ads/AdsLoadingOverlay.kt` vẽ trong `MainActivity`.
  - A047: `ui/dialog/AdLoadingDialog.kt` host ở `MainNavigation`, dùng cho resume và làm `loading` của `FullscreenAdObserver` (inter / reward nạp lúc bấm). `inter_inapp` của A047 không có loading.
  - App đã làm: A049 (10/2026) theo A048: `AdsManager.showInterWithLoading`, `showLoadingDialog`. Dialog lấy từ A047 (`ui/dialog/AdLoadingDialog.kt`), host 1 lần ở cuối `AppNavigation`.
- **Remote config**:
  - `time_show_loading_ads` (Long ms): A048, A049 `1000`; a039 cùng tên `500`, dùng ở `ui/common/widget/InterAdTrigger.kt`.
  - Thời gian chờ nạp `app_resume` = `timeout` của nameSpace mà placement `app_resume` trỏ tới. Số của từng app và bẫy RC `ads_config` đè file local: xem DEV-16.
- **Placement / tracking**:
  - `inter_inapp` và mọi inter khác trừ splash (A048 thêm `inter_after_ob`); `app_resume`.
  - `overlay_show` `OvlAdsLoading`.
- **Cách làm**:
  1. Mọi inter trừ splash đi qua 1 hàm có bước loading (A048, A049 `AdsManager.showInterWithLoading`):
     - unit chưa `SUCCESS`, hoặc loading đang hiện: gọi tiếp ngay, không loading;
     - còn lại: bật state loading, chờ `time_show_loading_ads`, rồi `showFullScreen`.
  2. Inter in-app: tắt loading ở `onNextAction` / `onAdFailedToShow` / `onAdClosed` (và khi lỗi), không tắt ở `onAdShow`.
     App resume thì SDK tự gọi `hideResumeLoading` lúc ad hiện, nạp hụt hoặc hết timeout.
  3. App resume dùng chung state qua 2 hook `showResumeLoading` / `hideResumeLoading`, gán trong `init` của `AdsManager` (A047, A048, A049).
  4. Host đúng 1 chỗ ở gốc UI, chặn back và chạm, tag `OvlAdsLoading`.
  5. Gộp state loading vào cờ "đang có ad trên màn" (A048 `isAdCoveringScreen`, A049 `isAdOnScreen`). Popup / noti khác đọc cờ này để không bật lên lúc loading (A049: noti kill-app ở `MainActivity.onStop`; A048: rating, tracking màn).
- **Bẫy**:
  - Tắt loading ở `onAdShow` thì app điều hướng lúc đóng ad (A048) lộ màn cũ 1 nhịp lúc ad vừa đóng.
  - Lottie random: lúc Lottie đang parse thì khung đầu chỉ có chữ (A049, máy thật, 10/2026). File nặng thì chờ lâu hơn (chưa đo).
    - A048 đã bỏ 3 file nặng nhất (154–316KB, commit `c68793f`), còn 6 file ≤ 16KB. A047, A049 còn 2 file khoảng 300KB.
  - Không vẽ gì lúc SDK nạp `app_resume` thì user thao tác tới hết `timeout`, rồi ad bật đè bất ngờ (A049 bản đầu, timeout 30000, sửa 10/2026).
- **QC**:
  - Trigger inter lúc có ad: loading khoảng `time_show_loading_ads` rồi mới tới ad; logcat `overlay_show` `OvlAdsLoading`.
  - Trigger lúc chưa có ad: đi tiếp ngay, không loading.
  - Home → nền → mở lại: loading hiện ngay, tắt khi ad hiện. No-fill: tắt ngay khi nạp hụt. Mạng chậm: tắt khi hết `timeout`. Cả 2 ca không có ad.

## EXT-NATIVE-POOL — Native pool dùng chung cho mọi native của app (mượn ad, POLITE / FORCED) — ngoài sheet

> Không có dòng trong sheet MO nên không có MO-ID. Skill nhận mục này qua prompt ("native pool", "mượn ad", "pool
> native", "1 lượt load"…). Nguồn chính: spec **"Native Pool FO: Rule, Load & Case"** của MO (@Andiez, cập nhật
> 10/11/2026, PDF). Spec này thay spec "Shared native pool — design" của ticket A052 P5210 (10/2026), bản chỉ phủ
> Language/Onboard (xem "Biến thể" dưới). Dòng dán sheet MO ghi `EXT-NATIVE-POOL (ngoài sheet)`. Chuẩn: **A013**.

- **Yêu cầu** (spec 10/11/2026):
  - 1 pool cho **mọi native của app**:
    - các màn FO: Language, Language Alt, Select, Select Alt, Select Loading, Native Preparing, các trang Onboard,
      trang FSN;
    - các màn trong app và dialog;
    - native của Splash;
    - native của màn resume.
  - Ngoài pool: inter, app open, banner, native full splash.
  - Mỗi slot có 1 **ô chủ** (1 placement, có thể kèm nameSpace). Ô thứ 2 cùng placement (buffer, trang 2 carousel) là
    ô riêng. Mỗi ô giữ tối đa 1 ad.
  - Slot chưa có ad hợp lệ thì **mượn** ad của ô khác và vẽ bằng layout của slot mình. Impression, click, doanh thu
    vẫn ghi cho `ad_unit_name` của ô gốc; `ad_placement` theo màn đang hiện.
  - Load có 2 kiểu:
    - **POLITE**: có ô nào đang load thì bỏ luôn;
    - **FORCED**: luôn load.
  - RC `native_fo_config.native_pool_enabled` bật/tắt tất cả. Tắt thì mọi native chạy như trước khi có pool.
- **Nghiệm thu**:
  1. **Vòng đời:**
     - Pool tạo lazy ở lần đầu có code chạm vào khi RC bật, thường ngay ở Splash.
     - RC tắt thì không bao giờ tạo. Mọi chỗ hỏi "pool bật?" đọc RC, không chạm object pool.
     - Tạo pool không tự load: chỉ claim / preload / refresh mới load.
     - Pool sống tới khi process chết. Vào Home không reset ad. `endFo` chỉ bỏ giữ chỗ của các màn FO user không tới.
  2. **Ô:**
     - Ô đang load hoặc đang giữ ad còn hạn thì mọi lệnh load là no-op, kể cả FORCED (tap ngôn ngữ nhiều lần ở Alt
       vẫn chỉ 1 ad).
     - Chỉ refresh (`reload`) mới thay được ad đã hiện hoặc đã fail. SDK không load lại ad chưa hiện.
     - Ad ở trong ô tới khi bị refresh đè, hoặc quá **55 phút** kể từ lúc fill, kể cả ad đã hiện. Pool tự tính tuổi, vì
       `isExpired` của SDK chỉ áp cho ad chưa hiện.
  3. **Gate:**
     - Gate đóng khi có ô bất kỳ `LOADING` / `TIMEOUT`, tính cả lượt FORCED. A013 tính thêm unit all price (`_all`),
       dù unit này nằm ngoài pool.
     - Gate đóng thì POLITE bị **bỏ hẳn**: không xếp hàng, gate mở lại cũng không tự load.
     - Nhiều ô trong 1 lượt chỉ kiểm gate 1 lần, POLITE đi hết hoặc bỏ hết. Ví dụ: preload 2 ô của màn sau, claim trang
       onboard + preload FSN kế, các slot cùng 1 màn.
     - Placement tắt trong `ads_config` là no-op.
  4. **Chọn ad.** Mỗi slot chọn lại mỗi khi pool đổi, và chỉ khi màn ở `STARTED` trở lên. Ad quá 55 phút bị loại
     trước. Thứ tự:
     1. ad của chính ô chủ, kể cả đã hiện;
     2. ad chưa hiện mới nhất (theo lúc fill);
     3. ad đã hiện mới nhất (theo lúc impression);
     4. shimmer: ô chủ đang load thì shimmer SDK; pool có ô đang load thì shimmer theo layout của slot;
     5. không ai load thì ẩn slot.

     Ad tươi thắng ad đã hiện: slot đang mượn ad đã hiện thì đổi sang ngay khi pool có ad chưa hiện. Ad bị đổi ra không
     bị huỷ.
  5. **Không cho mượn:**
     - ad mà chủ đang có mặt trên màn, kể cả khi chủ chưa kịp vẽ;
     - ad đang nằm ở slot khác: 1 `NativeAd` chỉ ở 1 view; 2 slot dựng cùng 1 lượt không lấy trùng ad;
     - ad preload đang giữ chỗ cho màn / trang sau, tới khi slot đó xuất hiện hoặc hết FO;
     - Native Preparing: không cho mượn, cũng không đi mượn.
  6. **Trường hợp riêng:**
     - Refresh fail: slot giữ view ô của mình, không đổi sang ad mượn.
     - Trang 1px (`native_impression_1_pixel`): chỉ vẽ ad của chính nó, không mượn, không refresh.
     - Màn resume che màn dưới: slot màn dưới đóng băng, không nhận ad mới. Slot đã nhường ad vẽ khoảng trống cùng
       chiều cao để layout không xê dịch.
  7. **Render:**
     - Ad của ô: view SDK với layout của ô.
     - Ad mượn: inflate layout + theme của slot (theo `ads_config`) rồi bind dữ liệu ad. Không tự reload lúc resume,
       không chạy action click.
     - Cùng ad và view còn thì không bind lại. Đổi ad thì tạo `NativeAdView` mới, không `destroy` `NativeAd` cũ.
     - Layout do slot quyết định: ad nào cũng hiện được ở slot nào, kể cả giữa layout thường và full screen.
     - Premium hoặc chưa consent: ẩn.
     - Mỗi chỗ vẽ native rẽ nhánh theo RC: pool bật → view pool; tắt → đúng view có trước khi có pool. View pool không
       tự kiểm RC.
  8. **Ai request, khi nào.** `*` = FORCED khi `force_call_ads_full_ob = true` (mặc định); `false` thì vẫn các request
     đó nhưng POLITE.
     - **Splash:** native Splash load cùng inter. Preload FORCED* bước kế nếu là Select / Onboard / Home (Home: 2 ô,
       giữ chỗ từ lúc hiện inter splash). Bước kế là Language thì không preload.
     - **Language:** claim POLITE lúc vào màn.
     - **Language Alt:** claim FORCED lúc mở và mỗi lần tap ngôn ngữ (no-op khi đã có ad). Lúc mở thì preload bước kế
       FORCED*.
     - **Language và Language Alt khi quay lại:** refresh FORCED nếu slot đang vẽ ad của mình, rồi claim POLITE.
     - **Select:** claim + preload Select Alt, thêm Native Preparing khi Skip hiện (FORCED*).
     - **Select Alt:** claim + preload Select Loading. Đổi lựa chọn thì refresh ô.
     - **Select Loading:** claim + preload trang onboard đầu + FSN.
     - **Native Preparing:** request lúc bấm Skip, luôn FORCED.
     - **Onboard**, mỗi lần tới 1 trang: claim trang hiện tại + preload FSN kế, 1 lượt FORCED*.
       - Không load trang trước / sau thường.
       - FSN chưa có (preload fail) thì trang ngay trước nó preload lại.
       - Lướt ngược về trang cũ: claim là no-op, trang hiện lại ad của nó.
     - **Trang onboard cuối:** preload FORCED 2 ô Home nếu đi thẳng Home. Còn màn giới thiệu tính năng thì không preload.
     - **Màn giới thiệu tính năng, Home, màn trong app, dialog:** claim POLITE lúc slot vào màn, gom cả màn 1 lượt,
       không preload. Home gọi thêm `endFo`.
  9. **Click:** mọi ad trong pool, của mình hay mượn, là **NONE**: không `next_screen`, không reload, không reload all
     price. Quay lại màn thì refresh thay ad vừa bị click.
  10. **Quay lại màn** (resume lần 2 trở đi, back về màn cũng tính):
      - Slot đang vẽ ad của mình: refresh FORCED. Ad cũ ở lại tới khi ad mới về.
      - Lần đầu vào màn, và lúc trang pager vừa thành trang hiện tại: không refresh.
      - Slot đang mượn: không refresh.
  11. **Màn resume** (app có ScrResume, RC `resume_config.resume_type` = `welcome`):
      - Rời app không request gì.
      - Mở màn resume thì refresh native resume FORCED. Slot chọn theo thứ tự: native resume (kể cả đã hiện) → ad màn
        dưới vừa hiện → ad chưa hiện mới nhất → ad đã hiện mới nhất. Nhờ vậy luôn có ad hiện ngay.
      - Màn dưới đóng băng trong lúc màn resume hiện, không có impression.
      - Đóng màn resume: màn dưới lấy lại ad và refresh ad đã hiện của nó. Không refresh native resume lúc đóng.
      - Ad full screen còn đè lúc quay lại: chờ ad tắt hẳn rồi mới mở màn resume, tối đa 10 s.
      - Click ad rồi quay lại vẫn mở màn resume, trừ click trên màn native full screen hoặc trên chính màn resume.
  12. **`native_pool_enabled = false`:**
      - Không tạo pool.
      - Mỗi màn tự load bằng view SDK, reload lúc resume, preload như trước.
      - Click theo `actionClicked`.
      - Màn resume load native riêng.
      - Onboard load trang trước / hiện tại / sau mỗi lần đổi trang.
- **SDK** (xtechads, đối chiếu 1.8.6 ở A013): **không có pool**.
  - `NativeBannerGroupView` chỉ vẽ ad của unit nó nhận, với layout của placement đã load (tới SDK 1.9.1 chưa có tham số
    layout). View tự `loadAd` lúc vào composition và lúc `ON_RESUME` khi nameSpace để `reloadWhenResume: true`. Action
    click chạy theo `actionClicked` sau resume.
  - `NativeAd` và layout của placement / adunit **bị ẩn khỏi Kotlin** (SDK ship không kèm Kotlin metadata). A013 đọc qua
    1 file Java (`ads/SdkNative.java`). Đổi bản SDK mà member bị đổi tên thì build gãy đúng ở file đó; R8 đổi tên cả hai
    nên bản release an toàn.
  - Ad mượn bind bằng `NativeAdUtil.populateUnifiedNativeAdView`, cùng binder `NativeBannerGroupView` dùng.
  - Listener impression / click / revenue gắn vào `NativeAd` lúc load, nên ad mượn vẫn log cho unit gốc.
  - Cách cũ của A052 (xtechads 1.8.3): lấy không được `NativeAd`, nên vẽ ad mượn bằng chính view SDK của unit cho mượn.
    Layout khi đó theo placement gốc, không theo slot, lệch spec mới.
- **Chuẩn = A013.** Đọc **code bản mới nhất**: pool đang làm trên nhánh version, có thể chưa merge `main`. Lúc đối chiếu
  (13/11/2026) code mới nhất ở `origin/v1.3.0` @`8c5875d`. Đọc bằng `git fetch` rồi `git show origin/<nhánh>:<file>`,
  **không checkout** trong repo người khác đang làm.
  - **Đọc trước** `CLAUDE.md` của A013. Đây là tài liệu sống của chính app ref: luật, quyết định, cách test.
    - § "FO native pool": luật 0–6 và kết quả test.
    - § "Welcome resume": luật 7 (native resume trong pool).
    - § "Reload all price after a native ad click": chỉ áp khi pool tắt.
    - § "Buffer ad on LanguageAlt / SelectAlt".
  - Đường dẫn tính từ `app/src/main/java/com/example/a013_recovery/`:
    - `ads/NativePool.kt`: toàn bộ logic, không phụ thuộc màn (unit test `NativePoolTest`).
      - `request`: POLITE / FORCED, `reload`, nhiều unit 1 lượt.
      - `claim` / `flushClaims`: gom claim cùng frame, kiểm gate 1 lần.
      - `preload` / `reserve`: giữ chỗ. `newSlot` / `dispose`: slot đăng ký ô chủ.
      - `pick` / `choose`: thứ tự chọn. `pickCarousel`: carousel.
      - `hold` / `release`, `drawsOwn`, `isFree`.
      - `endFo`; `beginResume` / `endResume` / `isLentToResume`.
      - `hasAd` (tuổi 55 phút, `MAX_AD_AGE_MS`); `isLoading` / `anyLoading` (gate, gồm `gateUnits`).
      - `init` bọc `onClicked` của từng unit để click NONE.
    - `ads/NativePoolView.kt`:
      - `rememberPoolPick`: chọn + giữ ad, refresh khi quay lại màn;
      - `PoolNative`: slot màn trong app, claim lúc vào;
      - `PoolNativeView`: slot FO / carousel / resume;
      - `PoolShimmer`, `CoveredNativeView`, `NativeUnitView`, `BorrowedNativeView` (vẽ ad mượn bằng layout của slot).
    - `ads/AdsManager.kt`:
      - `nativePool`: khai các unit, `fullScreenUnits` (Native Preparing), `freshOnPreload`, `gateUnits`, `isEnabled`;
      - `inAppUnits`, `poolEnabled`, `drawsInPool`;
      - `requestNative`, `loadInApp`, `preloadNative`, `requestOnboardPage`, `refreshNative`;
      - `forceObSelect`, `forceCarousel`, `clickActionOf`;
      - `preloadAdsFO` (pool bật thì bỏ qua Language, Onboard Feature, Home), `preloadFirstFsob`, `resumeNativeSource`.
    - `ads/NativeObAdSlot.kt`: slot Language / Onboard lúc pool **tắt** (giữ reload all price sau click).
    - `ads/NativeCarousel.kt`: carousel 2 trang Language / Alt, phần mở rộng A013.
    - `ads/WelcomeResume.kt` (`NativeSource`), `ui/screen/resume/HeldLifecycleOwner.kt`,
      `ui/screen/resume/WelcomeResumeScreen.kt`.
    - `domain/preference/SharedPrefs.kt`: `RcGroup` `native_fo_config` và `resume_config`.
    - Call site (khoảng 35 file: Language, Select, Onboard, Home, Scan, dialog…): `git grep -nE` với
      `PoolNative\(|PoolNativeView\(|requestOnboardPage|requestNative\(|preloadNative\(`.
- **Remote config**: parameter JSON `native_fo_config` (String, `RcGroup`). Field của pool:
  - `native_pool_enabled` (Boolean, `true`): bật pool cho toàn app, kèm resume và click NONE.
  - `force_call_ads_full_ob` (Boolean, `true`): native Onboard / Select đi FORCED; `false` = vẫn các request đó nhưng
    POLITE. Refresh lúc quay lại màn và Native Preparing lúc Skip luôn FORCED.
  - `native_impression_1_pixel` (Boolean, A013 `true`; spec ghi "do app đặt"): trang onboard kề chừa 1px để có
    impression trước (MO-64..67). Độc lập với `native_pool_enabled`.
  - `force_call_carousel` (Boolean, `true`): chỉ khi app có carousel Language (RC phẳng `carousel_1_language`). Mọi
    request của carousel đi FORCED; `false` = carousel giữ gate POLITE.
  - Cùng group nhưng thuộc mục khác: `click_reload_all_price`, `language_alt_submit_delay`, `language_alt_after_delay`.
  - **`ads_config`:**
    - Mọi nameSpace native trong pool để `reloadWhenResume: false`, vì pool tự refresh. Để `true` thì view SDK load
      thêm 1 lượt ngoài pool, không qua gate.
    - Bản `ads_config` trên Firebase thắng bản bundled: báo MO sửa trên Firebase.
    - `actionClicked` không còn tác dụng khi pool bật, nhưng vẫn giữ cho lúc pool tắt. Không dùng `disable` cho
      nameSpace pool: unit bị reset rồi bị claim lại.
  - Tên key: spec đã đặt tên, nên dùng tên của spec. App đang có key cũ (A052 `native_pool_logic`) thì hỏi user giữ key
    cũ hay chuyển sang key của spec (Q55).
- **Cách làm** (app chưa có pool):
  1. **Hỏi trước khi code**, vì pool đổi hành vi ad đã ship. Hỏi:
     - phạm vi: cả app như spec, hay chỉ FO;
     - app có màn resume (`resume_config`) không; không có thì bỏ nghiệm thu 11;
     - có carousel Language không;
     - default `force_call_ads_full_ob` và `native_impression_1_pixel`;
     - có theo A013 ở điểm lệch spec không (Q54).
  2. Đọc A013 `CLAUDE.md` § FO native pool rồi `ads/NativePool.kt` bản mới nhất.
     - Logic class không phụ thuộc màn: port theo đúng cấu trúc, chỉ đổi danh sách unit theo placement của app.
     - Port cả unit test.
  3. Thêm các field vào `native_fo_config`. App đã gom RC thì thêm vào group đang có, theo EXT-RC-GROUP. Getter
     `poolEnabled` đọc RC, không chạm pool.
  4. Khai pool lazy trong `AdsManager`:
     - danh sách unit: mọi native trừ native full splash;
     - Native Preparing vào `fullScreenUnits`;
     - unit all price vào gate.
  5. Rẽ nhánh mọi chỗ vẽ native: `poolEnabled` → view pool; tắt → giữ nguyên view cũ, không sửa nhánh cũ.
     - Slot có unit có thể nằm ngoài pool (trang FSN vẽ ad dư của native full splash): rẽ theo `drawsInPool(unit)`.
     - Cờ pool lấy qua Koin ở đầu composable, hoặc trong guard `LocalInspectionMode`, để Content còn `@Preview` được.
  6. Thay preload FO cũ bằng claim / preload theo nghiệm thu 8 (pool bật thì `preloadAdsFO` bỏ qua các bước không
     preload). Bỏ reset ad trên đường đi (`resetAdsBeforeSelect`, lúc vào Home…); vào Home gọi `endFo`.
  7. Ad mượn: vẽ bằng layout + theme của slot. Kiểm bản SDK của app: member đọc qua Java có thể khác tên. SDK mới có
     API lấy `NativeAd` / layout thì dùng API đó.
  8. Nối phần còn lại:
     - click NONE;
     - refresh lúc quay lại màn (chỉ resume lần 2 trở đi);
     - trang 1px;
     - đóng băng màn dưới màn resume, nếu app có màn resume.
  9. Sửa `ads_config` bundled (`reloadWhenResume: false` cho mọi nameSpace pool), và báo MO sửa bản trên Firebase.
  10. Verify trên máy:
      - pool bật và tắt, có carousel và không;
      - `force_call_ads_full_ob` cả `true` lẫn `false`;
      - đi hết case 1–11 ở QC.

  **App đã có pool bản cũ:**
  - Audit theo nghiệm thu ở trên và lập bảng khác biệt so với A013.
  - Hỏi user nâng lên spec mới hay giữ (Q55). Không tự gỡ tính năng đang ship.
- **Tương tác với mục khác khi pool bật:**
  - MO-37/38/39, MO-45/46/47, MO-54..60, MO-93: action sau click không còn tác dụng, vì click NONE. Giữ code cho lúc
    pool tắt.
  - MO-41, MO-50, MO-62 (cấu hình reload): pool tự refresh. Claim trang onboard không bị chặn bởi RC `reload_ob*` /
    `reload_fsn` cũ, vì claim chỉ load ô đang thiếu ad. `reloadWhenResume` phải `false`.
  - MO-64..67 (impression 1px): giữ qua `native_impression_1_pixel`. Trang 1px chỉ vẽ ad của nó.
  - MO-98 (buffer Language Alt): chỉ chạy khi pool tắt. Pool bật thì ad không đổi theo ngôn ngữ mới; ô buffer vẫn là ô
    riêng trong pool.
  - Native full splash (MO-59 / FSN): ngoài pool. Trang FSN mượn ad dư của native full splash theo đường riêng.
  - Welcome resume (`resume_config`): `native_resume` là 1 ô trong pool.
  - Reload all price sau click (A013 P4898, unit `_all`): chỉ khi pool tắt. Unit `_all` vẫn tính vào gate.
- **A013 lệch spec** (đã chốt với user A013; ghi lại để không "sửa" nhầm):
  - `freshOnPreload` (11/11/2026): preload trang FSN / Native Preparing đang ở trạng thái IMPRESSED thì reload để có ad
    mới, như cửa sổ 3 trang lúc pool tắt. Spec coi đây là no-op. App khác: Q54.
  - Carousel Language (`carousel_1_language`, `force_call_carousel`): ngoài spec, port từ A048.
- **Biến thể ở app khác** (đối chiếu 13/11/2026 trên nhánh đang checkout ở máy, có thể không phải bản mới nhất):
  - A014 (v1.4.4): cùng họ A013 (`NativePool`, `native_fo_config`), đã có `endFo`, `beginResume`, `inAppUnits`.
  - A048 (v1.0.5), a037 (v1.1.6): `NativePool` cùng họ nhưng mới phủ FO. Chưa có `endFo`, pool cho màn resume, in-app.
  - A052 (v1.0.3): `NativeAdPool` theo spec cũ P5210. Khác spec mới:
    - RC phẳng `native_pool_logic`;
    - chia 2 nhóm template (native vừa / full screen), không mượn chéo;
    - load soft / urgent;
    - nạp sẵn 1 trang kế;
    - FSN tự sang trang sau 10 s;
    - RC `lock_swipe_ob` khoá vuốt Onboard.

    Spec mới không có FSN tự sang trang và khoá vuốt: app nào đã có thì giữ, không thêm cho app mới.
- **Bẫy** (A013 10–11/2026, A052 10/2026):
  - Chạm object pool để hỏi bật/tắt là tạo pool ngay cả khi RC tắt. Luôn đọc RC.
  - Kiểm gate từng ô trong 1 lượt: ô đầu vừa load đã đóng gate, các ô sau luôn bị bỏ (Home có 2 native).
  - Slot đăng ký ô chủ bằng `RememberObserver`, không dùng `DisposableEffect`. Trang pager dựng sẵn rồi bỏ đi bị
    abandoned: `DisposableEffect` không chạy, slot chặn ad của chủ mãi.
  - 2 view cùng 1 `NativeAd`: AdMob tính cho view gắn sau cùng, view cũ `destroy` có thể gỡ luôn bản mới. Owner chờ slot
    đang mượn nhả ad (1 lượt chọn) rồi mới vẽ.
  - `reloadWhenResume: true` trên nameSpace pool: view SDK tự load ngoài pool, thành 2 impression mỗi lần vào màn.
  - Màn dưới resume trong lúc ScrResume đang hiện: native reload sau overlay, có impression không ai thấy, log sai
    `screen_name`. A013 dùng lifecycle owner giữ màn dưới ở `STARTED`, quyết định ngay lúc event đến;
    `rememberLifecycleOwner(maxLifecycle)` chặn trễ 1 frame.
  - Refresh lúc trang pager vừa thành trang hiện tại sẽ thay ad user vừa thấy (đã gặp ở Ob1 và trang FS).
  - Loading card của carousel phải cao bằng ad sắp hiện (`CoveredNativeView`), không thì layout nhảy khi ad về.
  - Slot không có gì để vẽ thì không compose view SDK: view sẽ tự load unit lúc resume, ngoài pool.
  - Placement tắt trong `ads_config` (`isEnable: false`) thì slot không vẽ gì: không mượn, không shimmer.
- **QC** (theo case của spec; A013 log bằng `adb logcat NativePool:D TrackingEvent:D`: `request <placement> force=…`,
  `drop […]`, `clear, kept […]`):
  - **Chuẩn bị ad:**
    - Bản test fill đều nên khó thấy case mượn. Ưu tiên bản release có ad thật.
    - Hoặc làm như A013 `CLAUDE.md` luật 6: trỏ nameSpace pool vào sample unit của Google + `useLocalAdsConfig`, test
      xong trả lại.
  - **Case 1, 3 (Language → Alt):**
    - Language vào màn: mượn ad Splash hoặc shimmer, rồi đổi sang ad của mình.
    - Tap ngôn ngữ: Alt mượn ad Language, rồi đổi sang ad Alt.
    - Ad preload cho bước kế không bị Alt mượn.
  - **Case 2:** Language fail hết thì mượn ad Splash; không có gì thì ẩn. Không retry tới khi Language resume lại.
  - **Case 4–6 (Onboard):**
    - Trang đầu và trang FSN có sẵn ad. Trang sau mượn rồi đổi khi ad của trang về.
    - Lướt ngược: hiện lại ad cũ, không request mới.
    - Đổi trang không load trang trước / sau thường.
  - **Case 7 (Home):** user cũ có ad ngay sau inter splash. Log `clear, kept […]` lúc vào Home.
  - **Case 8:**
    - Back hoặc ra nền rồi về: slot đang vẽ ad của mình refresh, ad cũ ở tới khi ad mới về. Slot đang mượn không
      refresh.
    - Click ad: không sang màn, không reload; quay lại thì có ad mới.
  - **Case 9:** `resume_type = welcome`, ra nền rồi về. ScrResume hiện ngay 1 ad. Màn dưới không có impression trong
    lúc ScrResume mở.
  - **Case 10:** `force_call_ads_full_ob = false`: thấy `drop […]` ở các preload, nhưng màn nào cũng vẫn có ad của mình.
  - **Case 11:** `native_pool_enabled = false`: không còn log `NativePool`; ad, click, resume chạy như bản trước.
  - **Trước release:** soát `ads_config` trên Firebase: mọi nameSpace pool đều `reloadWhenResume: false`.

## CC-2 — Bắt xem N reward ad mới được dùng tính năng (ứng viên)

- **Yêu cầu**:
  - User bấm dùng tính năng thì phải xem đủ N ad reward mới được xử lý. N chỉnh bằng RC.
  - User thoát app hoặc thoát tính năng thì reset bộ đếm.
  - Gọi ad không được thì toast "Ad not available right now, pls try again later".
  - Sheet: chưa làm (28/05/2026).
  - Ảnh tham khảo: popup "Unlock Generation", nút "Watch Ad (3/10)".
- **SDK**:
  - `ads/adunit/adgroup/view/FullscreenAdObserver.kt`: `FullscreenAdObserver(placement, isRequested, onDismissRequest, screen, onUserEarnedReward, preloadOnEnter, onAdShow, onAdClosed(earned), onFailed, loading)`.
  - Format `reward` / `reward_interstitial` lấy theo `ads_config`.
  - `onFailed` được gọi khi placement tắt, không fill, hoặc hết timeout.
- **Chuẩn A013**: KHÔNG có. A013 không có namespace reward; pref `recover_ad_type` không ai đọc.
- **Mẫu**:
  - a037 `LevelAutoCleanScreen`: `FullscreenAdObserver` placement `reward_autoclean`.
    - `onAdClosed(earned)`: bắt đầu tính năng.
    - `onFailed`: gọi `onStartAdFailed()`.
    - Inter fail: toast `ad_not_available`.
  - A045 `ads/AdsEffects.kt` `rememberRewardGate`: fail thì cho chạy luôn, NGƯỢC với CC-2. Xem thêm `docs/features/reward-inter-ads.md`.
  - a034 `RewardAdHost`.
  - A014 `ui/dialog/AdsErrorDialog.kt`.
- **Remote config**: ĐỀ XUẤT `reward_required_count` (Long, mặc định `1`). Nếu nhiều tính năng cần N khác nhau thì dùng `reward_required_count_<feature>`.
- **Cách làm**:
  1. Bộ đếm nằm trong state của tính năng, không lưu pref.
  2. Mỗi lần `earned` thì +1.
  3. Đủ N thì chạy tính năng và reset bộ đếm.
  4. Reset khi rời tính năng (dispose / `onCleared`) và khi app xuống nền (theo spec).
  5. Ad fail: toast, giữ nguyên số đã xem.
  6. Nút hiện tiến độ (k/N).
  7. Sau mỗi lần đóng ad thì preload sẵn ad kế tiếp.
- **App đã làm: A049** (N = 1, không có bộ đếm; 10/2026). Các nút có icon ad theo sheet Ad script: Scan (Palm
  Analysis, Life Guide), Check Compatibility, Read my card, Check now.
  - `reward_all` nạp lúc bấm (OvlAdsLoading) hoặc nạp sẵn khi vào Home, theo RC `position_load_reward`
    (`button` / `home`, như A047).
  - Reward không chạy được (placement tắt, đã mua, consent không cho ad): kiểm lại lúc bấm, chạy tính năng luôn, không
    toast (16/10). Trước đó điều kiện chỉ chốt lúc tạo ViewModel, nên RC về muộn làm user kẹt ở toast lỗi.
  - Tải ad lỗi (no fill, mất mạng, lỗi tải): RC `reward_fail_continue` (Boolean, mặc định `true`; user chọn tên
    19/10, chưa app nào có). `true` chạy tính năng như đã xem ad; `false` ở lại màn + toast `cannot_fetch_ads`
    ("Can't fetch ads"; A013 có sẵn string này kèm bản dịch nhưng không dùng). Ref khác: A047 báo lỗi, không chạy;
    A045 chạy luôn (Q53).
  - Đóng ad trước khi nhận thưởng: ở lại màn.
  - 4 nút làm lại ở màn kết quả không dùng reward mà dùng inter `inter_replace_reward` (MO-82).
- **Bẫy**:
  - Chỉ đếm khi `earned` = true. Đóng sớm thì không tính.
  - N lớn làm UX tệ, cần MO chốt mức.
  - Nút phải ghi rõ là xem quảng cáo (policy: reward ad phải do user chủ động chọn).
  - Không được chặn user vĩnh viễn khi mạng hoặc ad lỗi: fail thì cho thử lại.
- **QC**:
  - N = 1 và N = 3.
  - Đóng ad giữa chừng.
  - Mất mạng.
  - Ra nền rồi vào lại: bộ đếm về 0.
