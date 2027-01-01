plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
    id("org.jetbrains.kotlin.plugin.serialization")
}

val server = providers.gradleProperty("varaq.server").get().trimEnd('/')
val keyFile: String? = System.getenv("VARAQ_KEYSTORE")

android {
    namespace = "app.varaq"
    compileSdk = 36

    defaultConfig {
        applicationId = "app.varaq.android"
        minSdk = 26
        targetSdk = 36
        versionCode = 1
        versionName = "1.0"
        buildConfigField("String", "SERVER", "\"$server\"")
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    signingConfigs {
        if (keyFile != null) {
            create("store") {
                storeFile = file(keyFile)
                storePassword = System.getenv("VARAQ_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("VARAQ_KEY_ALIAS")
                keyPassword = System.getenv("VARAQ_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"))
            // Without a key of your own the app can be tried on a phone, but no store takes it.
            signingConfig = signingConfigs.getByName(if (keyFile != null) "store" else "debug")
        }
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    androidResources {
        localeFilters += "fa"
    }

    // The app chooses its language itself, so no store may leave it out.
    bundle { language { enableSplit = false } }

    testOptions {
        unitTests.isReturnDefaultValues = true
        animationsDisabled = true
    }

    lint {
        // Versions are raised on purpose, not because a newer one came out.
        disable += setOf("GradleDependency", "AndroidGradlePluginVersion", "NewerVersionAvailable", "OldTargetApi")
        abortOnError = true
    }
}

kotlin {
    compilerOptions {
        optIn.addAll(
            "androidx.compose.material3.ExperimentalMaterial3Api",
            "androidx.compose.foundation.ExperimentalFoundationApi",
            "androidx.compose.foundation.layout.ExperimentalLayoutApi",
        )
    }
}

// The file comes from the Firebase console. Without it the app works as before and counts nothing.
if (file("google-services.json").exists()) apply(plugin = "com.google.gms.google-services")

dependencies {
    implementation(platform("androidx.compose:compose-bom:2026.05.01"))
    implementation("androidx.compose.material3:material3")
    implementation("androidx.activity:activity-compose:1.13.0")
    implementation("androidx.core:core-ktx:1.18.0")
    implementation("androidx.media3:media3-exoplayer:1.10.1")
    implementation("androidx.media3:media3-session:1.10.1")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.11.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.11.0")

    implementation(platform("com.google.firebase:firebase-bom:35.3.0"))
    implementation("com.google.firebase:firebase-analytics")
    // Analytics brings a fragment library too old for the permission question in MainActivity.
    constraints { implementation("androidx.fragment:fragment:1.8.9") }

    testImplementation("junit:junit:4.13.2")

    androidTestImplementation("androidx.test:runner:1.7.0")
    androidTestImplementation("androidx.test:core:1.7.0")
    androidTestImplementation("androidx.test.ext:junit:1.3.0")
    androidTestImplementation("androidx.test.uiautomator:uiautomator:2.3.0")
}
