# اپ ورق برای اندروید

اپ نیتیو با Kotlin و Jetpack Compose، برای اندروید ۸ به بالا، روی گوشی و تبلت. همان صفحه‌ها و امکانات [اپ آی‌فون](../ios/README.md) را دارد و از `/api/v1` همین سایت استفاده می‌کند.

## اجرا

پوشهٔ `android` را در Android Studio باز کنید و Run را بزنید. بدون Android Studio، با JDK 17 و Android SDK:

```
cd android
./gradlew assembleRelease
```

فایل نصب در `app/build/outputs/apk/release` ساخته می‌شود. اپ به سایتی وصل می‌شود که نشانی‌اش در `gradle.properties`، در خط `ketabch.server` است.

### سرور آزمایشی

برای کار بدون سایت اصلی، سرور آزمایشی را از ریشهٔ ریپو و داخل محیط پایتون پروژه اجرا کنید. کتاب‌هایش ساختگی است و به پایگاه دادهٔ شما دست نمی‌زند:

```
python ios/Tools/demo_server.py
adb reverse tcp:5055 tcp:5055
cd android && ./gradlew -Pketabch.server=http://localhost:5055 installDebug
```

## پیش از انتشار

- اپ به `varaq.online` وصل می‌شود. اگر دامنه عوض شد، آن را در `gradle.properties` بگذارید. سایت باید HTTPS داشته باشد.
- برای بازار، مایکت یا Google Play کلید امضای خودتان لازم است. بدون آن، فایل نصب با کلید آزمایشی امضا می‌شود و فقط برای امتحان خوب است. کلید را بسازید و جای امنی نگه دارید؛ با گم شدنش دیگر نمی‌شود اپ را به‌روز کرد:

  ```
  keytool -genkeypair -v -keystore ketabch.jks -alias ketabch -keyalg RSA -keysize 4096 -validity 10000
  export KETABCH_KEYSTORE=$PWD/ketabch.jks KETABCH_KEYSTORE_PASSWORD=… KETABCH_KEY_ALIAS=ketabch KETABCH_KEY_PASSWORD=…
  ./gradlew assembleRelease bundleRelease
  ```

  کلید و رمزش را در ریپو نگذارید. ریپو عمومی است.
- شناسهٔ اپ `app.ketabch.android` است و پس از انتشار عوض نمی‌شود. برای هر نسخهٔ تازه، `versionCode` را در `app/build.gradle.kts` یکی بالا ببرید.
- متن قوانین و حریم خصوصی سایت باید منتشر شده باشد؛ اپ به آن‌ها پیوند می‌دهد.
- اپ مثل نسخهٔ آی‌فون عمداً دکمه یا پیوند خرید اشتراک ندارد. فروشگاه‌ها فروش اشتراک داخل اپ را به پرداخت خودشان محدود می‌کنند. کاربری که در سایت مشترک شده، با ورود به حساب به همه‌چیز دسترسی دارد.

## ساختار

کد در `app/src/main/kotlin/app/ketabch` است:

| پوشه | کار |
| --- | --- |
| `app` | شروع اپ، حساب کاربر، مسیرها، رنگ‌ها و قلم، نوار پایین (گوشی) و نوار کناری (تبلت)، یادآوری روزانه |
| `server` | ارتباط با سرور، مدل‌ها، تصویرها |
| `reading` | صفحهٔ مطالعه (همهٔ ایده‌ها در یک صفحه)، هایلایت، کتاب‌های آفلاین و صف ارسال پیشرفت |
| `listening` | پلیر صوت (Media3)، خط زمان کل کتاب، کنترل از اعلان و صفحهٔ قفل، تایمر خواب |
| `screens` | صفحه‌های شروع و پرسش‌ها، خانه، کوتاه، جستجو، کتاب، کتابخانه، قفسه‌ها، حساب |

قلم وزیرمتن و نمادهای Material همراه اپ هستند؛ مجوزهایشان در پوشهٔ `licenses` است.

## تست

`.github/workflows/android.yml` تست‌های واحد و lint را اجرا می‌کند، فایل نصب را می‌سازد و یک مسیر کامل کاربر را روی شبیه‌ساز گوشی و تبلت می‌رود. فایل نصب و اسکرین‌شات‌ها در Artifacts می‌مانند. روی کامپیوتر خودتان: `./gradlew testDebugUnitTest`، و با شبیه‌ساز و سرور آزمایشیِ روشن، `tools/walk.sh phone`.
