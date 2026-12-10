package com.quotedaily.app.data.repository

import com.quotedaily.app.data.preferences.SessionData
import com.quotedaily.app.data.preferences.SessionPreferences
import com.quotedaily.app.data.remote.ApiClientFactory
import com.quotedaily.app.data.remote.dto.*
import kotlinx.coroutines.flow.Flow
import kotlinx.serialization.json.Json
import retrofit2.HttpException
import java.util.UUID

class QuoteDailyRepository(
  private val prefs: SessionPreferences,
  private val clientFactory: ApiClientFactory,
) {
  val sessionFlow: Flow<SessionData> = prefs.sessionFlow
  private val json = Json { ignoreUnknownKeys = true }

  private fun parseError(t: Throwable): String {
    if (t is HttpException) {
      val raw = t.response()?.errorBody()?.string()
      if (!raw.isNullOrBlank()) {
        runCatching {
          return json.decodeFromString<ErrorDetailDto>(raw).detail
        }
      }
      return "Server returned HTTP ${t.code()}"
    }
    return t.message ?: "Network error. Check your backend URL and internet connection."
  }

  suspend fun <T> safeCall(block: suspend () -> T): Result<T> {
    return try {
      Result.success(block())
    } catch (t: Throwable) {
      Result.failure(IllegalStateException(parseError(t), t))
    }
  }

  suspend fun login(email: String, fullName: String, serverUrl: String): Result<EmailLoginResponseDto> = safeCall {
    prefs.updateApiBaseUrl(serverUrl)
    val api = clientFactory.getApi(serverUrl)
    val res = api.login(EmailLoginRequestDto(email = email.trim(), fullName = fullName.trim()))
    prefs.saveAuth(res.accessToken, res.user.email, res.user.fullName)
    val fcm = prefs.currentSession().fcmToken
    if (fcm.isNotBlank()) {
      runCatching { api.registerFcmToken(FcmTokenRequestDto(fcm)) }
    }
    res
  }

  suspend fun syncFcmToken(token: String) {
    prefs.saveFcmToken(token)
    val session = prefs.currentSession()
    if (session.token.isNotBlank()) {
      runCatching { clientFactory.getApi().registerFcmToken(FcmTokenRequestDto(token)) }
    }
  }

  suspend fun logout() {
    prefs.clearAuth()
  }

  suspend fun getMe(): Result<UserSummaryDto> = safeCall { clientFactory.getApi().getMe() }

  suspend fun updateProfile(fullName: String): Result<UserSummaryDto> = safeCall {
    val updated = clientFactory.getApi().updateProfile(UpdateProfileRequestDto(fullName.trim()))
    prefs.saveAuth(prefs.currentSession().token, updated.email, updated.fullName)
    updated
  }

  suspend fun getTodayDailyQuotes(): Result<DailyQuotesResponseDto> = safeCall {
    clientFactory.getApi().getTodayDailyQuotes()
  }

  suspend fun accessDailyQuote(quotationId: String): Result<DailyQuoteAccessResponseDto> = safeCall {
    clientFactory.getApi().accessDailyQuote(quotationId)
  }

  suspend fun generateRedeemedQuote(theme: String? = null): Result<GenerateRedeemedQuoteResponseDto> = safeCall {
    val idemKey = UUID.randomUUID().toString()
    clientFactory.getApi().generateRedeemedQuote(
      idempotencyKey = idemKey,
      body = GenerateRedeemedQuoteRequestDto(theme = theme?.takeIf { it.isNotBlank() }, idempotencyKey = idemKey),
    )
  }

  suspend fun getRedeemedHistory(): Result<List<QuotationDto>> = safeCall {
    clientFactory.getApi().getRedeemedQuoteHistory()
  }

  suspend fun redeemCode(code: String): Result<RedeemCodeResponseDto> = safeCall {
    clientFactory.getApi().redeemCode(RedeemCodeRequestDto(code.trim()))
  }

  suspend fun submitRedeemRequest(fullName: String, email: String, quantity: Int): Result<RedeemRequestDto> = safeCall {
    clientFactory.getApi().submitRedeemRequest(
      CreateRedeemRequestDto(fullName = fullName.trim(), email = email.trim(), requestedQuantity = quantity),
    )
  }

  suspend fun getRedeemRequests(): Result<List<RedeemRequestDto>> = safeCall {
    clientFactory.getApi().getRedeemRequests()
  }

  suspend fun getLicenseHistory(): Result<List<LicenseHistoryDto>> = safeCall {
    clientFactory.getApi().getLicenseHistory()
  }

  suspend fun toggleFavorite(quotationId: String, currentlyFavorite: Boolean): Result<FavoriteToggleResponseDto> = safeCall {
    val api = clientFactory.getApi()
    if (currentlyFavorite) api.removeFavorite(quotationId) else api.addFavorite(quotationId)
  }

  suspend fun getFavorites(): Result<List<QuotationDto>> = safeCall {
    clientFactory.getApi().getFavorites()
  }

  suspend fun getNotificationPreferences(): Result<NotificationPreferencesDto> = safeCall {
    clientFactory.getApi().getNotificationPreferences()
  }

  suspend fun updateNotificationPreferences(
    dailyEnabled: Boolean,
    announcementsEnabled: Boolean,
    preferredTimeIst: String,
  ): Result<NotificationPreferencesDto> = safeCall {
    clientFactory.getApi().updateNotificationPreferences(
      UpdateNotificationPreferencesDto(dailyEnabled, announcementsEnabled, preferredTimeIst),
    )
  }

  suspend fun getNotificationHistory(): Result<List<NotificationHistoryDto>> = safeCall {
    clientFactory.getApi().getNotificationHistory()
  }
}
