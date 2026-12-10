package com.quotedaily.app.data.remote

import com.quotedaily.app.data.remote.dto.*
import retrofit2.http.*

interface QuoteDailyApi {
  @POST("api/auth/login")
  suspend fun login(@Body body: EmailLoginRequestDto): EmailLoginResponseDto

  @GET("api/users/me")
  suspend fun getMe(): UserSummaryDto

  @PATCH("api/users/me")
  suspend fun updateProfile(@Body body: UpdateProfileRequestDto): UserSummaryDto

  @POST("api/users/me/fcm-token")
  suspend fun registerFcmToken(@Body body: FcmTokenRequestDto): Map<String, String>

  @GET("api/users/me/license-history")
  suspend fun getLicenseHistory(): List<LicenseHistoryDto>

  @GET("api/daily-quotes/today")
  suspend fun getTodayDailyQuotes(): DailyQuotesResponseDto

  @POST("api/daily-quotes/{quotationId}/access")
  suspend fun accessDailyQuote(@Path("quotationId") quotationId: String): DailyQuoteAccessResponseDto

  @POST("api/redeemed-quotes/generate")
  suspend fun generateRedeemedQuote(
    @Header("Idempotency-Key") idempotencyKey: String,
    @Body body: GenerateRedeemedQuoteRequestDto,
  ): GenerateRedeemedQuoteResponseDto

  @GET("api/redeemed-quotes/history")
  suspend fun getRedeemedQuoteHistory(): List<QuotationDto>

  @POST("api/redeem")
  suspend fun redeemCode(@Body body: RedeemCodeRequestDto): RedeemCodeResponseDto

  @POST("api/redeem-requests")
  suspend fun submitRedeemRequest(@Body body: CreateRedeemRequestDto): RedeemRequestDto

  @GET("api/redeem-requests")
  suspend fun getRedeemRequests(): List<RedeemRequestDto>

  @GET("api/favorites")
  suspend fun getFavorites(): List<QuotationDto>

  @POST("api/favorites/{quotationId}")
  suspend fun addFavorite(@Path("quotationId") quotationId: String): FavoriteToggleResponseDto

  @DELETE("api/favorites/{quotationId}")
  suspend fun removeFavorite(@Path("quotationId") quotationId: String): FavoriteToggleResponseDto

  @GET("api/notifications/preferences")
  suspend fun getNotificationPreferences(): NotificationPreferencesDto

  @PUT("api/notifications/preferences")
  suspend fun updateNotificationPreferences(
    @Body body: UpdateNotificationPreferencesDto,
  ): NotificationPreferencesDto

  @GET("api/notifications/history")
  suspend fun getNotificationHistory(): List<NotificationHistoryDto>
}
