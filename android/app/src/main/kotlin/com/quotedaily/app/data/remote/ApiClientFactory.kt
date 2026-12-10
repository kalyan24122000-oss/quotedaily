package com.quotedaily.app.data.remote

import com.quotedaily.app.data.preferences.SessionPreferences
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import java.util.concurrent.TimeUnit

class ApiClientFactory(private val prefs: SessionPreferences) {
  private val json = Json {
    ignoreUnknownKeys = true
    isLenient = true
    coerceInputValues = true
  }

  @Volatile
  private var cachedBaseUrl: String = ""
  @Volatile
  private var cachedApi: QuoteDailyApi? = null

  fun getApi(baseUrlOverride: String? = null): QuoteDailyApi {
    val baseUrl = (baseUrlOverride ?: runBlocking { prefs.currentSession().apiBaseUrl })
      .trim()
      .let { if (it.endsWith("/")) it else "$it/" }

    val existing = cachedApi
    if (existing != null && cachedBaseUrl == baseUrl) {
      return existing
    }

    val logging = HttpLoggingInterceptor().apply {
      level = HttpLoggingInterceptor.Level.BASIC
    }

    val okHttp = OkHttpClient.Builder()
      .connectTimeout(20, TimeUnit.SECONDS)
      .readTimeout(45, TimeUnit.SECONDS)
      .writeTimeout(30, TimeUnit.SECONDS)
      .addInterceptor { chain ->
        val token = runBlocking { prefs.currentSession().token }
        val reqBuilder = chain.request().newBuilder()
        if (token.isNotBlank()) {
          reqBuilder.addHeader("Authorization", "Bearer $token")
        }
        chain.proceed(reqBuilder.build())
      }
      .addInterceptor(logging)
      .build()

    val retrofit = Retrofit.Builder()
      .baseUrl(baseUrl)
      .client(okHttp)
      .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
      .build()

    val api = retrofit.create(QuoteDailyApi::class.java)
    cachedBaseUrl = baseUrl
    cachedApi = api
    return api
  }
}
