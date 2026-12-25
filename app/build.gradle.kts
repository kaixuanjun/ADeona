plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

// 固定的发布签名由 CI/本机通过环境变量提供；缺失时 release 构建回退到 debug 签名，便于本地构建。
val adeonaReleaseStore: String? = System.getenv("ADEONA_KEYSTORE_PATH")?.takeIf { it.isNotBlank() }
val adeonaReleaseStorePassword: String? = System.getenv("ADEONA_KEYSTORE_PASSWORD")
val adeonaReleaseKeyAlias: String? = System.getenv("ADEONA_KEY_ALIAS")
val adeonaReleaseKeyPassword: String? = System.getenv("ADEONA_KEY_PASSWORD")
val adeonaHasReleaseSigning: Boolean = adeonaReleaseStore != null && file(adeonaReleaseStore).exists()

android {
    namespace = "com.adeona.app"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.adeona.app"
        minSdk = 26
        targetSdk = 34
        versionCode = 14
        versionName = "1.5.5"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        // jsDelivr 的 @main 分支缓存会在发布后长期返回旧清单，改走自有 Pages 的无缓存清单代理。
        val updateBaseUrl = (project.findProperty("adeonaUpdateBaseUrl") as String?)
            ?: "https://adeona-feedback.pages.dev/update/"
        // 内置当前线上反馈入口作为兜底；运行时仍优先使用 config.json 下发的地址，便于后续迁移。
        val feedbackEndpoint = (project.findProperty("adeonaFeedbackEndpoint") as String?)
            ?: "https://adeona-feedback.pages.dev/v1/feedback"
        buildConfigField("String", "UPDATE_BASE_URL", "\"$updateBaseUrl\"")
        buildConfigField("String", "FEEDBACK_ENDPOINT", "\"$feedbackEndpoint\"")
        buildConfigField("String", "GITHUB_REPO_URL", "\"https://github.com/kaixuanjun/ADeona\"")
        vectorDrawables {
            useSupportLibrary = true
        }
    }

    signingConfigs {
        if (adeonaHasReleaseSigning) {
            create("release") {
                storeFile = file(adeonaReleaseStore!!)
                storePassword = adeonaReleaseStorePassword
                keyAlias = adeonaReleaseKeyAlias
                keyPassword = adeonaReleaseKeyPassword
            }
        }
    }

    buildTypes {
        release {
            signingConfig = if (adeonaHasReleaseSigning) {
                signingConfigs.getByName("release")
            } else {
                signingConfigs.getByName("debug")
            }
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
        jniLibs {
            excludes += listOf("**/x86/**")
        }
    }

    testOptions {
        unitTests.isReturnDefaultValues = true
    }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.09.02")
    implementation(composeBom)
    androidTestImplementation(composeBom)

    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.5")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.5")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.5")
    implementation("androidx.activity:activity-compose:1.9.2")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("androidx.navigation:navigation-compose:2.8.0")
    implementation("com.google.android.material:material:1.12.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")

    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.18.0")
    implementation("dev.rikka.shizuku:api:13.1.5")
    implementation("dev.rikka.shizuku:provider:13.1.5")

    debugImplementation("androidx.compose.ui:ui-tooling")
    debugImplementation("androidx.compose.ui:ui-test-manifest")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.8.1")

    androidTestImplementation("androidx.test.ext:junit:1.2.1")
    androidTestImplementation("androidx.test.espresso:espresso-core:3.6.1")
    androidTestImplementation("androidx.compose.ui:ui-test-junit4")
}
