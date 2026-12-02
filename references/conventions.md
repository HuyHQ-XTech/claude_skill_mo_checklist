# Quy ước chung khi làm MO

Mục tiêu: dù app nào làm, cùng một mục MO thì tên, hành vi và cách track phải giống nhau. Riêng các app đã
phát hành thì không làm vỡ cấu hình MO đang chạy trên Firebase.

## 1. Thứ tự chọn tên

Áp cho **key Remote Config, placement ads, event tracking, ad unit/nameSpace, hằng OPEN_FROM/OPEN_TO**.
1. **Tên user hoặc ticket đưa** (vd ticket ghi rõ key `xxx`). Với tracking (event, param, giá trị
   `open_from`), PO còn ghi trong tab của app ở sheet "Universal Events & Parameters" (dòng "PO request",
   khối User Journey Event): tên ở đó tính là "ticket đưa".
2. **Tên app đang có.** Dò bằng `audit.py --item <ID>`: dòng `RC:` cho biết app đang dùng key chuẩn
   (`✓`) hay alias. Alias của mọi app nằm trong `catalog.json` (`rc_keys[].aliases`,
   `placements[].aliases`).
3. **Tên của app ref đang dùng:** mặc định A013 (bảng "Key Remote Config chuẩn" trong `CATALOG.md`). User
   chọn ref khác thì theo tên của ref, và ghi tên A013 tương ứng vào bảng khác biệt.

Kèm theo:
- Không đổi **kiểu** hoặc **đơn vị** của key đã phát hành. Ví dụ A013 dùng ms (`preload_lead_inter` =
  5000), còn a016/A045 dùng giây (`preload_inter_buffer_second` = 5). Tạo key mới theo chuẩn thì dùng
  đúng đơn vị của chuẩn.
- Theo **kiểu tổ chức RC** của app:
  - key phẳng `SharedPreferenceProperty("key", default)` như A013 và đa số app;
  - hoặc JSON nhóm (`language_config`, `onboard_config`, `noti_config`… ở a037, Langofy, a034, a045 từ v1.0.9,
    A047, A048, A049, A052 từ v1.0.3). Khi đó thêm field vào đúng nhóm và báo đường dẫn JSON cho MO. a045, A048, A049 đọc nhóm
    qua `RcGroup` (`domain/preference/RcGroup.kt`, khai nhóm trong `SharedPrefs.kt`), field lồng viết dạng
    `tick.size`, `lockscreen.slots`.
    A052 đặt tên field đúng bằng tên key phẳng cũ, JSON phẳng 1 tầng (`onboard_config.enable_onboard_1`). App đang
    key phẳng muốn chuyển sang JSON nhóm: làm theo `EXT-RC-GROUP` (`setup.md`), hỏi user chọn kiểu tên field trước.
- Theo **kiểu tên placement** của app: `language`/`language_alt`/`onboard_1`/`fs_onboard` (chuẩn A013) hay
  `native_lang`/`native_lang_alt`/`native_ob1`/`native_fsob` (a016, a037, a039, Langofy). App mới hoặc
  chưa có kiểu thì dùng chuẩn A013.
- Key mới bắt buộc có **default an toàn trong code**, tức là chưa fetch được RC thì app vẫn đúng hành vi
  mặc định MO muốn. Báo key + default cho MO trong báo cáo.
- Giá trị RC đưa thẳng vào thư viện (base URL Retrofit, màu, Uri) phải được kiểm, sai thì fallback, nếu không
  là crash. Vd A049 `PalmLineConfig.resolveBaseUrl`: chỉ nhận URL https mà `toHttpUrlOrNull` parse được.
- Mục MO thêm hoặc đổi key RC thì cập nhật **tài liệu RC của app** trong cùng commit. Khung mẫu: a037
  `docs/remote-config-group.md`, A049 `docs/features/remote-config.md` — bảng key (kiểu, ai đọc: App/SDK, từ phiên
  bản), quy tắc từng field, thời điểm có hiệu lực, bẫy, test case. Sheet "Remote config" trong file checklist PO
  của app: cách ghi ở §7.

## 2. Tên chuẩn A013 (ảnh chụp lúc viết — lệch thì theo code A013 hiện tại)

### Mở lại app & tracking nguồn mở
- Extra: `KEY_OPEN_FROM = "open_from"` (Int) và `KEY_OPEN_TO` (Int). Cả hai nằm ở `common/Constant.kt`.
- `OPEN_FROM_*`: `DEFAULT`, `DAILY_NOTIFICATION`, `PINNED_NOTIFICATION`, `KILL_NOTIFICATION`,
  `REMINDER_NOTIFICATION`, `WINBACK_NOTIFICATION`, `NOTIFICATION_LOCKSCREEN`, `SHORTCUT`, `WIDGET`.
- `OPEN_TO_*`: tính năng đích (`PROTECTOR`, `RECOVERY_PHOTO`, `ENHANCE`, `JUNK`, `UNINSTALL`…). Đặt theo
  tính năng của từng app.
- Event **`app_open_from`**, param `open_from`, các giá trị:
  - `notification_daily`, `notification_pinned`, `notification_kill`, `notification_reminder`,
    `notification_winback`;
  - `notification_lock_screen` (hoặc `notification_lock_screen_un_support` khi không dùng được
    full-screen intent);
  - `widget`;
  - `shortcut` / `shortcut_<tính năng>` (vd `shortcut_uninstall`).
  - Mở từ file của app khác (open-with): A013 log `open_from_gallery`.
- Mọi đường mở lại app (noti, widget, shortcut, open-with) đều **đi qua Splash** (`CLEAR_TASK`) để ăn
  ads, rồi mới tới tính năng đích (MO-78).
- **Giá trị `open_from` PO chốt** (sheet "Universal Events & Parameters", dòng "PO request" của tab app,
  10/2026). App có tab này thì theo PO, không theo tên A013 ở trên:
  - `notification_pinned`, `notification_kill`, `notification_daily`, `notification_click_ads`, `shortcut`,
    `shortcut_uninstall`, `gallery`, `widget`, `home_screen` (homeapp);
  - mở thường từ launcher/recents = `app_{app_name}`. A048: tiền tố `app_` + `R.string.app_name` viết
    thường, giữ khoảng trắng (A049 ra `app_palm ai`; 16/10 đổi tên app thành Hastgy nên ra
    `app_hastgy`: đổi `app_name` là đổi giá trị tracking, phải báo MO/DA). A048/A049 log `app_open_from` ở **mọi** lượt mở, kể
    cả mở thường (`MainActivity.initArgs`);
  - `app_name` đọc theo ngôn ngữ app: A048 khai `translatable="false"`; A049 có bản dịch nhưng mọi locale giữ
    cùng một tên (từ 16/10 là "Hastgy"). Bản dịch nào đổi tên app thì giá trị này đổi theo ngôn ngữ;
  - loại PO chưa liệt kê, theo A048: `notification_win_back`, `notification_lockscreen`. Không dùng được
    full-screen intent: A048 bắn thêm event `notification_lockscreen_un_support` lúc post noti; A049 bắn event
    đó và còn dùng tên này làm giá trị `open_from` khi user bấm noti (như A013
    `notification_lock_screen_un_support`);
  - A048/A049 giữ ở enum `OpenFrom(trackingName, notificationType)`: `trackingName` = giá trị `open_from`,
    `notificationType` = param `type` của event `notification_clicked` (A048 `Tracking.logNotificationClicked`,
    A049 log thẳng trong `MainActivity.initArgs`).

### Placement (ads_config) cho luồng MO
- **Splash:** `splash` (+ `inter_splash_high`, `inter_splash_all`, `native_full_splash`, `bottom_splash`).
- **Language:** `language`, `language_alt`, `popup_lang` (popup xác nhận ngôn ngữ).
- **Select:** `select`, `select_alt`, `select_loading`, `native_preparing`.
- **Onboarding:** `onboard_1`, `onboard_2`, `onboard_3`, `fs_onboard`, `inter_ob_3`.
- **Trong app:** `inter_inapp`, `app_resume` (SDK tự lo), `exit`, `permission`.
- **`navigationFlow`** là danh sách `{key, value}`:
  - key: `splash_next`, `language_next`, `select_next`, `onboard_next`;
  - value: `language`, `select`, `onboard`, `home` (A045 thêm `uninstall`);
  - a016 dùng camelCase `splashNext` → giữ kiểu của app.

### Event tracking
- `screen_show` (`screen_name`, `prev_screen_name`), `button_click` (`button_name`, `screen_name`, …),
  `overlay_show` (`overlay_name`, `screen_name`). Tên màn = tên class Dest/Screen (`ScrSplash`,
  `ScrLanguageAlt`…), tên overlay = tag `Ovl…`.
- `iaa_request` / `iaa_loaded` / `iaa_fail_load` / `iaa_impression` / `iaa_fail_show` / `iaa_click` /
  `iaa_complete`: SDK tự bắn, có param `placement`.
- `sdk_init`: SDK tự bắn, đo thời gian init.
- **Tên track dùng chung cho màn/overlay/nút của mục MO** (theo `naming-rules.md` của skill `build-tracking`,
  đã có ở A048 và A049; tên nút `Btn` + PascalCase, không gạch dưới):
  - back cứng / vuốt back: `button_click` `button_name=BtnDeviceBack` (không dùng `device_back`);
  - popup mất mạng (MO-26): `OvlNoInternet`, nút `BtnOpenSettings`;
  - loading trước inter in-app và lúc SDK nạp `app_resume` (EXT-AD-LOADING): `overlay_show` `OvlAdsLoading`.
    `naming-rules.md` ghi tên này chưa thống nhất (a037 `OvlAdLoading`): app cũ giữ tên đang có trên sheet;
  - popup xác nhận ngôn ngữ (MO-86, MO-94): `OvlConfirmLanguage`, nút `BtnConfirm` / `BtnCancel` / `BtnClose`;
  - noti màn khoá (MO-95): `screen_show` `ScrNotificationLockScreen<N>` (N = layout 1, 2, 3), nút `BtnClick`
    (mở app) / `BtnNotiClose`;
  - màn Uninstall (MO-74, MO-91): `ScrUninstall`, nút thử tính năng `BtnTryNow<Feature>` (A048
    `BtnTryNowTranslate`…), không dùng 1 tên chung kèm param.
- **Param PO dùng chung** (dòng "PO request" của sheet trên): `language` = mã viết hoa (`EN`) ở `BtnNext` /
  `BtnApply` màn ngôn ngữ; `rating` = "1"…"5" và `rating_bad` ở `BtnSubmit` popup đánh giá. A048, a044,
  A049 gom ở object `TrackingParams` (`common/utils/TrackingParams.kt`): `rating_bad` = tên resource của lý
  do, chọn Other thì là chữ user gõ, cả hai viết thường + khoảng trắng → `_`.
- Event riêng của từng mục MO ghi trong field `events` của catalog. Muốn dựng sheet tracking đầy đủ thì
  dùng skill `build-tracking` (nếu repo có).

### Vị trí file (A013, gốc `app/src/main/java/<pkg>/`)

| Thành phần | File |
|---|---|
| Ads + luồng FO | `ads/AdsManager.kt` (+ `ads/InterSplashClickAction.kt`) |
| Key RC / prefs | `domain/preference/SharedPrefs.kt` |
| Noti | `domain/notification/{NotificationManager, NotificationReceiver, BootReceiver, LockScreenNotiManager, LockScreenNotiType}.kt` |
| Shortcut | `domain/shortcuts/ShortcutManager.kt` |
| Màn hình | `ui/screen/<màn>/{<Màn>Screen.kt, view/<Màn>Content.kt}` (splash, language, select, onboard, uninstall, lockscreen, webview…) |
| Back + inter | `ui/base/AppBackHandler.kt` |
| Buffer native | `ui/base/BufferedNative.kt` |
| Hằng deep link | `common/Constant.kt` |
| Routing mở lại app + `app_open_from` | `MainActivity.kt` |

App khác: đặt theo cấu trúc sẵn có của app (xem `stack-adapt.md` §2). **Đừng** tạo package mới song song
với package đang có cùng vai trò.

## 3. Code

- **Luật của repo ưu tiên hơn skill.** Gồm `CLAUDE.md` và `.claude/rules/*`, vd quy trình bắt buộc kiểu
  `agent-workflow.md`, checklist ANR, luật không comment.
  - Skill chỉ bổ sung phần repo không nói tới.
  - Không theo được luật nào của repo thì ghi lý do trong báo cáo.
- Theo `CLAUDE.md` / `.claude/rules` của repo: màu lấy từ `Color.kt`/theme, không hardcode; hạn chế
  comment; dùng toolkit UI sẵn có (`Modifier.onClick`, `BaseDialog`…).
- Repo cấm comment: **không** chèn `// TODO(mo)` vào code; chỉ liệt kê TODO(mo) trong báo cáo (file + chỗ cần
  thay).
- Thiếu asset/copy/ID thật thì dựng bản chạy được, đánh `// TODO(mo): <thiếu gì>` tại chỗ, và liệt kê
  trong báo cáo.
- Đụng manifest (receiver, activity, permission, intent-filter, shortcut) thì kiểm lại merged manifest
  và quyền runtime.
- Không init SDK nặng trong `Application.onCreate` khi process dậy nền (ANR). Theo luật crash/ANR của
  repo (`crash-anr-guard` nếu có).

## 4. Không làm

- Giả mạo cảnh báo/thông báo hệ thống (MO-87), hoặc ẩn đường gỡ app thật ở màn uninstall.
- Bật lại full-screen intent mà không hỏi user, hoặc spam để lách giới hạn của Android.
- Commit/push, đổi RC trên Firebase, ghi vào sheet MO/Product Hub khi user chưa đồng ý.
- Commit message (khi user bảo commit, ở repo app hay repo skill): **1 dòng tiếng Anh**, không thêm dòng tác giả
  (`Co-Authored-By`, "Generated with …"). Commit đứng tên người code theo `git config` sẵn có. User chốt 02/12/2026.

## 5. Khi app chuẩn A013 thay đổi

- Skill **không lưu code**. Recipe chỉ chỉ tới file + symbol của A013; lúc làm luôn đọc code A013
  **bản hiện tại**.
- Mỗi mục ghi `canonical.verified_commit`: commit lần cuối recipe được đối chiếu. `audit.py --app a013`
  (mục có `canonical.app` khác, vd EXT-AD-LOADING → a048, thì `--app` app đó) tự so file chuẩn với commit đó
  và báo `↺` nếu đã đổi. Khi đó:
  - theo code hiện tại;
  - người bảo trì sửa lời recipe;
  - cập nhật `verified_commit` (xem SKILL.md § update-catalog).
- Danh sách tên ở §2 (hằng `OPEN_FROM_*`, placement, đường dẫn file) là ảnh chụp lúc viết. Nguồn đúng là
  `common/Constant.kt`, `app/config/ads_config.json`… của A013 hiện tại.

## 6. Mẫu báo cáo sau khi apply

```
## MO-95 — Noti lock screen · app a036 (v1.1.1) · ref: A013
Trạng thái: Done (build :app:assembleTestDebug PASS) — chưa commit

File đã đổi
- app/src/main/java/.../LockScreenNotiManager.kt (mới)
- app/src/main/AndroidManifest.xml (+ LockScreenActivity, USE_FULL_SCREEN_INTENT)

Remote config (MO tạo/kiểm trên Firebase)
| Key | Kiểu | Default | Nguồn tên |
| noti_lockscreen_enable | Boolean | true | chuẩn A013 (app chưa có) |

Placement / tracking: … (nameSpace + placement mới phải thêm cả vào ads_config trên Firebase) · Phụ thuộc đã kiểm: MO-78 (đã có)
QC: … (xem references/notifications.md § MO-95)
TODO(mo): copy 3 slot noti, ảnh minh hoạ

Thay đổi hành vi đã phát hành (cần MO/PO xác nhận trước khi release)
- … (hành vi cũ → mới, lý do, ticket cũ nếu có)

Câu hỏi mở đang theo mặc định: Q22 (không set CATEGORY_ALARM), …
Quyết định đã tự chọn (khi không hỏi được user): …
Build: baseline <lệnh> PASS/FAIL (thời gian) → sau khi sửa PASS/FAIL; file build bị bẩn (nếu có)
Lỗi ngoài phạm vi phát hiện được (nên tách ticket): …

[Nếu ref ≠ A013] Khác biệt ref aXXX vs A013
| Khía cạnh | aXXX (đã làm theo) | A013 | Nhận xét |
Nghiệm thu ref thiếu, chưa thêm (hỏi user; còn thì mục là Partial): …
Chỗ khác ref vì luật repo: …

Diff: git -C <repo> diff (hoặc đường dẫn patch nếu làm trong worktree)
Dòng cho sheet MO: MO-95 | Noti lock screen | a036 v1.1.1 | Done | chờ QC
(mục ngoài sheet: EXT-AD-LOADING (ngoài sheet) | Loading trước ad full-screen | a049 v1.0.1 | Done | …)
```

## 7. Ghi RC vào sheet "Remote config" của file checklist PO

Dùng khi user nhờ "cập nhật RC của version vào sheet", hoặc ở bước 3 của `/mo-checklist qc-docs`. File `.xlsx`
checklist PO của app, tab "Remote config", cột Key · Type · Default · Meaning · Version note (có app ghi "Version").
- Sheet là của PO/MO: chỉ ghi khi user yêu cầu. Sheet online (Lark, Google) thì hỏi trước khi ghi.
- Mỗi dự án 1 file riêng. Chưa có file thì nhờ user gửi, đừng lấy file của app khác.

**Lấy danh sách thay đổi của version:**
- Base = nhánh version trước (nhánh stacked thì là nhánh cha chưa merge, vd `origin/v1.0.3`).
- Diff `SharedPrefs` + các nhóm `RcGroup` giữa base và HEAD:
  - key mới;
  - key đổi default;
  - key đổi tên hoặc kiểu;
  - key bị gỡ.
- Đối chiếu `docs/features/remote-config.md` của app.
- Diff placement / nameSpace của `app/config/ads_config.json` để cập nhật dòng `ads_config`.
- Key có trong code nhưng sheet còn thiếu từ các version trước: liệt kê và hỏi user có thêm không.

**Cách ghi từng cột (user chốt 19/11/2026, A049):**
- **Key / Type / Default:**
  - Type theo cách sheet đang ghi (`String`, `Long`, `Boolean`, `JSON`).
  - Default = giá trị app dùng khi chưa có RC. JSON viết 1 dòng.
- **Meaning:** thật ngắn, liệt kê, PO/MO đọc lướt là hiểu (user nhắc "chữ còn nhiều quá", 19/11/2026).
  - Tối đa khoảng 3 dòng; JSON nhiều field thì 1 dòng mỗi field. Mỗi dòng khoảng 60 ký tự trở xuống.
  - Dòng đầu: key điều khiển cái gì, vd `Cách nạp reward_all:`.
  - Các dòng sau: giá trị → tác dụng, vd `home = nạp sẵn khi vào app`, `free_chat_limit: cứ N câu trả lời hiện 1 inter
    (0 = tắt)`.
  - Chỉ nêu cái PO cần để chọn giá trị. Bỏ:
    - điều kiện biên, hành vi khi lỗi hay khi thiếu ad;
    - thời điểm có hiệu lực;
    - hướng dẫn MO;
    - tên ad unit / namespace.
    Chi tiết đó nằm ở tài liệu RC của app.
  - KHÔNG ghi ở cột này: số version ("từ v1.0.4", "trước v1.0.4", "mặc định đổi ở…"), mã ticket, ngày, lịch sử ("bản
    trước đọc nhầm key…"), chi tiết code / SDK (tên class, cơ chế cache).
- **Version note:** mọi ghi chú phiên bản nằm ở đây, cũng ngắn.
  - Key mới: `Từ vX (Pxxxx)`; key SDK thêm `(SDK)`.
  - Thay đổi sau đó nối thêm sau dấu `;`. Vd `Từ v1.0.1; v1.0.4: mặc định button → home (P6204)`, `v1.0.4: thêm
    inter_ai_chat, bỏ 3 placement backup splash`.
  - Ghi chú lịch sử đáng biết (đổi tên key, bản cũ đọc key khác) cũng để ở đây, 1 cụm ngắn.
- **Vị trí:** key SDK để trên, key app để dưới. Dòng mới thêm vào cuối bảng, không chèn giữa (chèn phải đánh số lại cả
  phần dưới).
  - Key đổi default hoặc đổi nghĩa: sửa đúng ô trên dòng cũ, không thêm dòng.
- **Phần bỏ thì gạch ngang chữ, không xoá** (user dặn 20/10/2026 ở A045, làm theo ở A050 26/11):
  - Key không còn đọc: gạch Key / Type / Default / Meaning của dòng; Version note không gạch, ghi `Bỏ từ vX` (có key
    thay thì `Bỏ từ vX, thay bằng splash_config.high_logic`).
  - Field bỏ trong JSON: chỉ gạch đoạn của field đó trong ô Default và dòng tương ứng trong Meaning. Cắt đoạn gạch sao
    cho bỏ nó đi thì JSON còn lại vẫn hợp lệ, để MO copy thẳng lên Firebase được.
  - Version tách từ nhánh cũ hơn (không chứa commit của version liền trước; kiểm bằng
    `git merge-base --is-ancestor`): key / field của version liền trước mà version này không có cũng gạch, Version note
    ghi `vX: không có (tách từ vY)`.
- **Style: dùng style hiện có của sheet, không tô màu đánh dấu** (user chốt 02/12/2026, thay quy tắc tô cam 18/11).
  - Lý do: user copy ô từ file này lên file thật (Lark); có màu đánh dấu thì phải chỉnh lại style.
  - Ô sửa giữ style của chính ô đó. Dòng mới lấy style hay gặp nhất của từng cột, không lấy dòng cuối (có thể đang
    gạch).
  - Nền cần bỏ, kể cả ô đang có sẵn: nền cam `#F4B084` của các bản skill cũ, và nền trùng màu chữ. File xuất từ Lark hay
    gán nền = màu chữ (A047: `#0A0A0A` cho mọi ô dữ liệu), mở Excel / WPS thấy đen kịt. Nền thật của sheet (vd xám nhạt
    `#F6F6F6` ở A050) thì giữ. `rc_sheet.py plain` dọn các nền này cho cả tab.
  - Phần thay đổi liệt kê trong báo cáo cho user / PO thay cho tô màu.

**Ghi file `.xlsx`: dùng `scripts/rc_sheet.py`.** Script đã gói các luật bên dưới.
- `rc_sheet.py dump <file>`: in các dòng (số dòng, key, cờ `nền` / `nền cần bỏ` / `gạch` / `gạch 1 phần`). Thêm
  `--key <k> --full` để xem đủ nội dung ô, đoạn gạch hiện dạng `~~…~~`.
- `rc_sheet.py apply <file> <plan.json> --label "RC vX" [--dry-run]`. Plan là danh sách thao tác:
  - `append` nối "; …" vào ô, giữ đoạn đang gạch;
  - `text` / `runs` ghi lại ô; `runs` = các đoạn kèm cờ gạch;
  - `strike_row` gạch cả dòng (trừ Version note);
  - `new_row` thêm dòng cuối bảng.

  Định dạng plan ghi ở đầu file script.
- `rc_sheet.py plain <file> --label "bỏ nền"`: dọn nền cần bỏ ở cả tab (nền cam cũ, nền trùng màu chữ); giữ font,
  gạch, căn lề, nội dung, nền thật.
- Script không ghi file nếu kiểm sau khi ghi không đạt. Lỗi thì sửa plan, đừng sửa tay XML. Chỉ sửa tay khi script
  không làm được, và vẫn theo các luật dưới.

Luật ghi file (script đã làm theo; cần biết khi sửa tay):
- Sao lưu file gốc cạnh file (`<tên> (backup trước RC vX).xlsx`) trước khi ghi.
- Không lưu lại file bằng openpyxl: nó làm mất ảnh, comment, threaded comment, metadata. Sửa thẳng XML của đúng sheet
  trong zip:
  - giá trị ghi dạng inline string; đoạn gạch là rich text run có `<strike/>`;
  - giữ `xf` của ô; nền cần bỏ thì clone `xf` với `fillId` = nền thường của cột (hoặc 0); gạch cả ô = clone font kèm
    `<strike/>`;
  - các entry khác của zip giữ nguyên từng byte.
- Tìm dòng bằng mọi thứ tự thuộc tính: thẻ `row` có thể mang `ht` / `customHeight` trước `r`. Tìm thiếu thì tạo dòng
  trùng, Excel báo file lỗi (đã gặp 18/11 ở A049). Thẻ `sheet` / `Relationship` có file viết dạng không tự đóng.
- Font trong `styles.xml` có file viết `<name …></name>`: đổi sang `rFont` cho rich text thì đổi cả thẻ đóng.
- Dòng chỉ có vài ô (vd chỉ có cột E) thì chèn ô còn thiếu đúng thứ tự cột. Bảng thường có sẵn nhiều dòng trống đã
  định dạng: dòng mới là dòng ngay sau dòng có dữ liệu cuối cùng.
- Ô có hyperlink tự sinh (Lark / Excel tự nhận package `com.xxx` hay URL ví dụ thành link): khi viết lại mà bỏ chữ đó
  thì xoá thẻ `hyperlink` của ô, không thì ô mới vẫn bấm ra link cũ.
- User nhờ rút gọn cả dòng cũ thì áp đúng luật cột như trên: chuyển mã ticket, nguồn sheet sang Version note; ghi chú
  trạng thái tạm thời (vd app chưa có trên AppsFlyer) bỏ khỏi sheet và báo user.
- Đọc lại sau khi ghi:
  - chỉ entry định sửa thay đổi;
  - không có dòng trùng hay sai thứ tự;
  - giá trị, màu, đoạn gạch đúng;
  - hyperlink cũ còn nguyên.

## 8. Đồng bộ `ads_config` với Firebase trước khi gửi QC

Dùng ở bước 2 của `/mo-checklist qc-docs`, hoặc khi user nhờ "merge / check ads_config với Firebase".

**Vì sao.** RC `ads_config` trên Firebase thay nguyên file. QC / MO up file local lên thì mọi thứ MO đã sửa trên
Firebase mà file local chưa có sẽ bị đè: ID unit, `reloadWhenResume`, `isEnable`, nameSpace MO thêm… Ví dụ A47 v1.0.6
(02/12/2026): trên Firebase, MO đổi `reloadWhenResume` của 3 nameSpace sang `true`, file local vẫn để `false`.

**Gộp 3 phía** (`scripts/ads_config_sync.py`):
- **bản trước** = file ở nhánh version liền trước;
- **local** = file hiện tại, kể cả chưa commit = phần version này sửa;
- **remote** = bản đang chạy trên Firebase.

Kết quả = remote + phần version này sửa:
- remote đổi mà version này không đụng: giữ theo remote;
- version này đổi mà remote không đụng: lấy của version này;
- cả hai sửa cùng 1 chỗ khác nhau: xung đột, hỏi user.

Phần tử của list khớp nhau theo tên:
- nameSpace theo `nameSpace`, placement theo `placement`, unit theo `name`, theme / navigationFlow theo `key`;
- thứ tự unit trong waterfall là thứ tự ưu tiên: lấy theo bên đã đổi thứ tự; unit thêm cuối vẫn ở cuối.

**Lấy bản Firebase.**
- **Tốt nhất là template tải từ Firebase console:** Remote Config → ⋮ → Download current config file. File có đủ giá
  trị mặc định và mọi condition. Script in tên + biểu thức của các condition của `ads_config`.
  - Firebase chia `ads_config` theo version (hay gặp: condition theo `app.version`) thì hỏi user version này dùng giá
    trị nào, rồi truyền `--condition`.
- **Không có file thì đọc cache RC trên máy** (`--device`): file `files/frc_*_firebase_activate.json`, đọc qua `run-as`
  nên cần build debug. Các giới hạn:
  - máy chỉ thấy nhánh condition khớp với nó và 1 nhánh A/B;
  - app trên máy phải đúng version đang chuẩn bị (script báo khi lệch), vì condition theo version;
  - cache chỉ mới bằng lần fetch gần nhất (SDK fetch tối thiểu cách nhau `minimumFetchIntervalRc`, mặc định 3600 s).
    Muốn bản mới nhất: `pm clear` rồi mở app qua splash. Lệnh này xoá data app trên máy test, nên hỏi user trước.
- Báo user nguồn đã đọc (file hay máy, template version, giờ fetch).

**Các mục script bắt hỏi** (mã thoát 2):
- **Version này bỏ nameSpace / placement mà Firebase vẫn còn.** Firebase chia `ads_config` theo version thì bản cũ
  có giá trị riêng, bỏ được. Bản cũ đọc chung giá trị này thì phải giữ, không thì bản cũ mất ad.
  - Đừng tự thêm lại chỉ vì remote còn (A045 21/10/2026: thêm lại `reward_enhancer_high`, user bắt gỡ, vì 1.0.8 có
    condition RC riêng).
- **Firebase đã bỏ placement mà code vẫn gọi:** vị trí đó đang tắt im lặng ngoài thực tế.
- Kiểm thêm trên kết quả gộp: placement trỏ tới nameSpace không có; nameSpace bật mà không có unit; ID test Google ở
  nameSpace đang bật; 1 ID cho nhiều unit; placement code gọi (`AdGroupUnit.of("…")`) mà kết quả không có.

**Ghi file.**
- `--write` ghi vào `app/config/ads_config.json`:
  - phần không đổi giữ nguyên từng ký tự, kể cả file canh dòng tay như A013;
  - phần tử mới viết cùng kiểu dòng với phần tử cũ;
  - không dựng được đúng thì không ghi (cần `--allow-reformat` mới đổi format cả file).
- `--out <file>`: ghi ra chỗ khác, không đụng repo.
- Sau khi ghi:
  - build debug 1 lần;
  - không commit;
  - báo "gửi lại `app/config/ads_config.json` cho QC", kèm phần MO cần up (mục "Kết quả gộp khác remote").
- Liên quan Q1 (`open-questions.md`): khi release, file local phải bằng bản đang chạy trên Firebase.
