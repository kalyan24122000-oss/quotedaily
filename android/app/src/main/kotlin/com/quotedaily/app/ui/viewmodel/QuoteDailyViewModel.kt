package com.quotedaily.app.ui.viewmodel

import android.content.Context
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.quotedaily.app.BuildConfig
import com.quotedaily.app.data.remote.dto.*
import com.quotedaily.app.data.repository.QuoteDailyRepository
import com.quotedaily.app.notifications.NotificationScheduler
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class QuoteDailyUiState(
  val isAuthenticated: Boolean = false,
  val isLoading: Boolean = false,
  val isGeneratingRedeemed: Boolean = false,
  val serverUrl: String = BuildConfig.DEFAULT_API_BASE_URL,
  val user: UserSummaryDto? = null,
  val dailyResponse: DailyQuotesResponseDto? = null,
  val redeemedHistory: List<QuotationDto> = emptyList(),
  val favorites: List<QuotationDto> = emptyList(),
  val redeemRequests: List<RedeemRequestDto> = emptyList(),
  val licenseHistory: List<LicenseHistoryDto> = emptyList(),
  val notificationPreferences: NotificationPreferencesDto? = null,
  val notificationHistory: List<NotificationHistoryDto> = emptyList(),
  val authDisclosure: String = "",
  val statusMessage: String? = null,
  val errorMessage: String? = null,
)

class QuoteDailyViewModel(
  private val appContext: Context,
  private val repo: QuoteDailyRepository,
) : ViewModel() {
  private val _uiState = MutableStateFlow(QuoteDailyUiState())
  val uiState: StateFlow<QuoteDailyUiState> = _uiState.asStateFlow()
  private val inFlightAccessIds = mutableSetOf<String>()

  init {
    viewModelScope.launch {
      repo.sessionFlow.collect { session ->
        val loggedIn = session.token.isNotBlank()
        _uiState.update {
          it.copy(
            isAuthenticated = loggedIn,
            serverUrl = session.apiBaseUrl,
          )
        }
        if (loggedIn && _uiState.value.user == null) {
          refreshAll()
        }
      }
    }
  }

  fun clearMessages() {
    _uiState.update { it.copy(statusMessage = null, errorMessage = null) }
  }

  fun login(email: String, fullName: String) {
    viewModelScope.launch {
      _uiState.update { it.copy(isLoading = true, errorMessage = null, statusMessage = null) }
      repo.login(email, fullName).fold(
        onSuccess = { res ->
          _uiState.update {
            it.copy(
              isLoading = false,
              isAuthenticated = true,
              user = res.user,
              authDisclosure = res.authDisclosure,
              statusMessage = if (res.isNewUser) "Welcome! Account created for ${res.user.email}" else "Signed in as ${res.user.email}",
            )
          }
          refreshAll()
        },
        onFailure = { err ->
          _uiState.update { it.copy(isLoading = false, errorMessage = err.message) }
        },
      )
    }
  }

  fun logout() {
    viewModelScope.launch {
      NotificationScheduler.cancelAll(appContext)
      repo.logout()
      _uiState.value = QuoteDailyUiState(serverUrl = _uiState.value.serverUrl)
    }
  }

  fun refreshAll() {
    viewModelScope.launch {
      _uiState.update { it.copy(isLoading = true, errorMessage = null) }
      val me = repo.getMe()
      val daily = repo.getTodayDailyQuotes()
      val redeemed = repo.getRedeemedHistory()
      val favs = repo.getFavorites()
      val requests = repo.getRedeemRequests()
      val licenses = repo.getLicenseHistory()
      val prefs = repo.getNotificationPreferences()
      val notifHistory = repo.getNotificationHistory()

      prefs.getOrNull()?.let { p ->
        repo.cacheNotificationSettings(p.dailyEnabled, p.announcementsEnabled, p.preferredTimeIst)
        NotificationScheduler.scheduleDailyReminder(appContext, p.preferredTimeIst, p.dailyEnabled)
        NotificationScheduler.scheduleAnnouncementSync(appContext, p.announcementsEnabled || p.dailyEnabled)
      }
      notifHistory.getOrNull()?.firstOrNull()?.let { newest ->
        if (repo.currentSession().lastSeenNotificationId.isBlank()) {
          repo.saveLastSeenNotificationId(newest.id)
        }
      }

      _uiState.update { state ->
        state.copy(
          isLoading = false,
          user = me.getOrNull() ?: state.user,
          dailyResponse = daily.getOrNull() ?: state.dailyResponse,
          redeemedHistory = redeemed.getOrNull() ?: state.redeemedHistory,
          favorites = favs.getOrNull() ?: state.favorites,
          redeemRequests = requests.getOrNull() ?: state.redeemRequests,
          licenseHistory = licenses.getOrNull() ?: state.licenseHistory,
          notificationPreferences = prefs.getOrNull() ?: state.notificationPreferences,
          notificationHistory = notifHistory.getOrNull() ?: state.notificationHistory,
          errorMessage = daily.exceptionOrNull()?.message ?: me.exceptionOrNull()?.message,
        )
      }
    }
  }

  fun accessDailyQuote(quotationId: String) {
    val alreadyAccessed = _uiState.value.dailyResponse?.quotations
      ?.firstOrNull { it.id == quotationId }?.isAccessedToday == true
    if (alreadyAccessed || !inFlightAccessIds.add(quotationId)) return

    viewModelScope.launch {
      try {
        repo.accessDailyQuote(quotationId).fold(
          onSuccess = { res ->
            _uiState.update { state ->
              val updatedQuotes = state.dailyResponse?.quotations?.map {
                if (it.id == quotationId) it.copy(isAccessedToday = true) else it
              }.orEmpty()
              state.copy(
                dailyResponse = state.dailyResponse?.copy(
                  dailyUsed = res.dailyUsed,
                  dailyRemaining = res.dailyRemaining,
                  redeemedBalance = res.redeemedBalance,
                  quotations = updatedQuotes,
                ),
                user = state.user?.copy(
                  dailyUsed = res.dailyUsed,
                  dailyRemaining = res.dailyRemaining,
                  redeemedBalance = res.redeemedBalance,
                ),
              )
            }
          },
          onFailure = { err ->
            _uiState.update { it.copy(errorMessage = err.message) }
          },
        )
      } finally {
        inFlightAccessIds.remove(quotationId)
      }
    }
  }

  fun generateRedeemedQuote(theme: String? = null) {
    viewModelScope.launch {
      _uiState.update { it.copy(isGeneratingRedeemed = true, errorMessage = null, statusMessage = null) }
      repo.generateRedeemedQuote(theme).fold(
        onSuccess = { res ->
          _uiState.update { state ->
            state.copy(
              isGeneratingRedeemed = false,
              redeemedHistory = listOf(res.quotation) + state.redeemedHistory,
              user = state.user?.copy(redeemedBalance = res.remainingBalance),
              dailyResponse = state.dailyResponse?.copy(redeemedBalance = res.remainingBalance),
              statusMessage = "New quotation generated! Remaining balance: ${res.remainingBalance}",
            )
          }
        },
        onFailure = { err ->
          _uiState.update { it.copy(isGeneratingRedeemed = false, errorMessage = err.message) }
        },
      )
    }
  }

  fun toggleFavorite(quote: QuotationDto) {
    viewModelScope.launch {
      repo.toggleFavorite(quote.id, quote.isFavorite).fold(
        onSuccess = { res ->
          _uiState.update { state ->
            val updateList: (List<QuotationDto>) -> List<QuotationDto> = { list ->
              list.map { if (it.id == quote.id) it.copy(isFavorite = res.isFavorite) else it }
            }
            state.copy(
              dailyResponse = state.dailyResponse?.copy(quotations = updateList(state.dailyResponse.quotations)),
              redeemedHistory = updateList(state.redeemedHistory),
            )
          }
          repo.getFavorites().onSuccess { favs ->
            _uiState.update { it.copy(favorites = favs) }
          }
        },
        onFailure = { err ->
          _uiState.update { it.copy(errorMessage = err.message) }
        },
      )
    }
  }

  fun redeemCode(code: String) {
    viewModelScope.launch {
      _uiState.update { it.copy(isLoading = true, errorMessage = null, statusMessage = null) }
      repo.redeemCode(code).fold(
        onSuccess = { res ->
          _uiState.update { state ->
            state.copy(
              isLoading = false,
              user = state.user?.copy(redeemedBalance = res.remainingBalance),
              dailyResponse = state.dailyResponse?.copy(redeemedBalance = res.remainingBalance),
              statusMessage = "${res.message} Balance: ${res.remainingBalance}",
            )
          }
          refreshAll()
        },
        onFailure = { err ->
          _uiState.update { it.copy(isLoading = false, errorMessage = err.message) }
        },
      )
    }
  }

  fun submitRedeemRequest(fullName: String, email: String, quantity: Int) {
    viewModelScope.launch {
      _uiState.update { it.copy(isLoading = true, errorMessage = null, statusMessage = null) }
      repo.submitRedeemRequest(fullName, email, quantity).fold(
        onSuccess = { req ->
          _uiState.update { state ->
            state.copy(
              isLoading = false,
              redeemRequests = listOf(req) + state.redeemRequests,
              statusMessage = "License request submitted (${req.requestedQuantity} quotations). Status: ${req.status}. No credits are added until you redeem an approved code.",
            )
          }
        },
        onFailure = { err ->
          _uiState.update { it.copy(isLoading = false, errorMessage = err.message) }
        },
      )
    }
  }

  fun updateProfile(fullName: String) {
    viewModelScope.launch {
      repo.updateProfile(fullName).fold(
        onSuccess = { updated ->
          _uiState.update { it.copy(user = updated, statusMessage = "Profile updated.") }
        },
        onFailure = { err ->
          _uiState.update { it.copy(errorMessage = err.message) }
        },
      )
    }
  }

  fun updateNotificationPreferences(dailyEnabled: Boolean, announcementsEnabled: Boolean, preferredTimeIst: String) {
    viewModelScope.launch {
      repo.updateNotificationPreferences(dailyEnabled, announcementsEnabled, preferredTimeIst).fold(
        onSuccess = { prefs ->
          repo.cacheNotificationSettings(prefs.dailyEnabled, prefs.announcementsEnabled, prefs.preferredTimeIst)
          NotificationScheduler.scheduleDailyReminder(appContext, prefs.preferredTimeIst, prefs.dailyEnabled)
          NotificationScheduler.scheduleAnnouncementSync(appContext, prefs.announcementsEnabled || prefs.dailyEnabled)
          _uiState.update { it.copy(notificationPreferences = prefs, statusMessage = "Notification preferences saved & scheduled.") }
        },
        onFailure = { err ->
          _uiState.update { it.copy(errorMessage = err.message) }
        },
      )
    }
  }
}

class QuoteDailyViewModelFactory(
  private val appContext: Context,
  private val repo: QuoteDailyRepository,
) : ViewModelProvider.Factory {
  @Suppress("UNCHECKED_CAST")
  override fun <T : ViewModel> create(modelClass: Class<T>): T {
    if (modelClass.isAssignableFrom(QuoteDailyViewModel::class.java)) {
      return QuoteDailyViewModel(appContext.applicationContext, repo) as T
    }
    throw IllegalArgumentException("Unknown ViewModel class: ${modelClass.name}")
  }
}
