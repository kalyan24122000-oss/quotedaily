package com.quotedaily.app.data.remote.dto

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class EmailLoginRequestDto(
  val email: String,
  @SerialName("full_name") val fullName: String = "",
)

@Serializable
data class UserSummaryDto(
  val id: String,
  val email: String,
  @SerialName("full_name") val fullName: String = "",
  @SerialName("is_blocked") val isBlocked: Boolean = false,
  @SerialName("daily_quota_limit") val dailyQuotaLimit: Int = 5,
  @SerialName("daily_used") val dailyUsed: Int = 0,
  @SerialName("daily_remaining") val dailyRemaining: Int = 5,
  @SerialName("redeemed_balance") val redeemedBalance: Int = 0,
  @SerialName("total_granted") val totalGranted: Int = 0,
  @SerialName("total_consumed") val totalConsumed: Int = 0,
  @SerialName("created_at") val createdAt: String = "",
)

@Serializable
data class EmailLoginResponseDto(
  @SerialName("access_token") val accessToken: String,
  @SerialName("token_type") val tokenType: String = "bearer",
  @SerialName("is_new_user") val isNewUser: Boolean = false,
  @SerialName("auth_disclosure") val authDisclosure: String = "",
  val user: UserSummaryDto,
)

@Serializable
data class UpdateProfileRequestDto(
  @SerialName("full_name") val fullName: String,
)

@Serializable
data class FcmTokenRequestDto(
  @SerialName("fcm_token") val fcmToken: String,
)

@Serializable
data class QuotationDto(
  val id: String,
  @SerialName("source_type") val sourceType: String,
  @SerialName("quotation_text") val quotationText: String,
  val author: String,
  val category: String,
  val language: String = "en",
  @SerialName("approval_status") val approvalStatus: String = "approved",
  @SerialName("is_manual") val isManual: Boolean = false,
  @SerialName("gemini_model") val geminiModel: String = "",
  @SerialName("is_favorite") val isFavorite: Boolean = false,
  @SerialName("is_accessed_today") val isAccessedToday: Boolean = false,
  @SerialName("created_at") val createdAt: String = "",
)

@Serializable
data class DailyQuotesResponseDto(
  @SerialName("batch_id") val batchId: String,
  @SerialName("batch_date") val batchDate: String,
  val timezone: String = "Asia/Kolkata",
  val status: String,
  @SerialName("gemini_model") val geminiModel: String = "",
  @SerialName("daily_quota_limit") val dailyQuotaLimit: Int = 5,
  @SerialName("daily_used") val dailyUsed: Int = 0,
  @SerialName("daily_remaining") val dailyRemaining: Int = 5,
  @SerialName("redeemed_balance") val redeemedBalance: Int = 0,
  @SerialName("resets_at_ist") val resetsAtIst: String = "",
  val quotations: List<QuotationDto> = emptyList(),
)

@Serializable
data class DailyQuoteAccessResponseDto(
  @SerialName("quotation_id") val quotationId: String,
  @SerialName("newly_counted") val newlyCounted: Boolean,
  @SerialName("daily_quota_limit") val dailyQuotaLimit: Int,
  @SerialName("daily_used") val dailyUsed: Int,
  @SerialName("daily_remaining") val dailyRemaining: Int,
  @SerialName("redeemed_balance") val redeemedBalance: Int,
)

@Serializable
data class GenerateRedeemedQuoteRequestDto(
  val theme: String? = null,
  @SerialName("idempotency_key") val idempotencyKey: String? = null,
)

@Serializable
data class GenerateRedeemedQuoteResponseDto(
  val quotation: QuotationDto,
  @SerialName("credits_deducted") val creditsDeducted: Int = 1,
  @SerialName("remaining_balance") val remainingBalance: Int,
  @SerialName("transaction_id") val transactionId: String,
)

@Serializable
data class RedeemCodeRequestDto(
  val code: String,
)

@Serializable
data class RedeemCodeResponseDto(
  val success: Boolean = true,
  val message: String,
  @SerialName("credits_granted") val creditsGranted: Int,
  @SerialName("remaining_balance") val remainingBalance: Int,
  @SerialName("license_masked") val licenseMasked: String,
)

@Serializable
data class CreateRedeemRequestDto(
  @SerialName("full_name") val fullName: String,
  val email: String,
  @SerialName("requested_quantity") val requestedQuantity: Int,
)

@Serializable
data class RedeemRequestDto(
  val id: String,
  @SerialName("full_name") val fullName: String,
  val email: String,
  @SerialName("requested_quantity") val requestedQuantity: Int,
  val status: String,
  @SerialName("admin_notes") val adminNotes: String? = null,
  @SerialName("generated_license_masked") val generatedLicenseMasked: String? = null,
  @SerialName("created_at") val createdAt: String = "",
)

@Serializable
data class LicenseHistoryDto(
  val id: String,
  @SerialName("license_id") val licenseId: String,
  @SerialName("code_masked") val codeMasked: String,
  @SerialName("credits_granted") val creditsGranted: Int,
  @SerialName("redeemed_at") val redeemedAt: String,
)

@Serializable
data class FavoriteToggleResponseDto(
  @SerialName("quotation_id") val quotationId: String,
  @SerialName("is_favorite") val isFavorite: Boolean,
)

@Serializable
data class NotificationPreferencesDto(
  @SerialName("daily_enabled") val dailyEnabled: Boolean,
  @SerialName("announcements_enabled") val announcementsEnabled: Boolean,
  @SerialName("preferred_time_ist") val preferredTimeIst: String,
  @SerialName("updated_at") val updatedAt: String = "",
)

@Serializable
data class UpdateNotificationPreferencesDto(
  @SerialName("daily_enabled") val dailyEnabled: Boolean,
  @SerialName("announcements_enabled") val announcementsEnabled: Boolean,
  @SerialName("preferred_time_ist") val preferredTimeIst: String,
)

@Serializable
data class NotificationHistoryDto(
  val id: String,
  @SerialName("notification_type") val notificationType: String,
  val title: String,
  val body: String,
  @SerialName("delivery_status") val deliveryStatus: String,
  @SerialName("created_at") val createdAt: String,
)

@Serializable
data class ErrorDetailDto(
  val detail: String = "Unexpected server error.",
)
