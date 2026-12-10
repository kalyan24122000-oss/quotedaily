package com.quotedaily.app.ui.navigation

import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.quotedaily.app.ui.screens.*
import com.quotedaily.app.ui.viewmodel.QuoteDailyViewModel

sealed class Screen(val route: String, val label: String, val icon: ImageVector) {
  data object Home : Screen("home", "Home", Icons.Default.Home)
  data object Daily : Screen("daily", "Daily 5", Icons.Default.Today)
  data object Redeemed : Screen("redeemed", "Redeemed", Icons.Default.AutoAwesome)
  data object Redeem : Screen("redeem", "Redeem", Icons.Default.CardGiftcard)
  data object Profile : Screen("profile", "Profile", Icons.Default.Person)
}

private val BOTTOM_TABS = listOf(
  Screen.Home,
  Screen.Daily,
  Screen.Redeemed,
  Screen.Redeem,
  Screen.Profile,
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun QuoteDailyNavGraph(viewModel: QuoteDailyViewModel) {
  val uiState by viewModel.uiState.collectAsState()
  val snackbarHostState = remember { SnackbarHostState() }

  LaunchedEffect(uiState.statusMessage, uiState.errorMessage) {
    val msg = uiState.statusMessage ?: uiState.errorMessage
    if (!msg.isNullOrBlank()) {
      snackbarHostState.showSnackbar(msg)
      viewModel.clearMessages()
    }
  }

  if (!uiState.isAuthenticated) {
    Scaffold(snackbarHost = { SnackbarHost(snackbarHostState) }) { padding ->
      Surface(modifier = Modifier.padding(padding)) {
        LoginScreen(
          uiState = uiState,
          onLogin = viewModel::login,
        )
      }
    }
    return
  }

  val navController = rememberNavController()
  val currentEntry by navController.currentBackStackEntryAsState()
  val currentRoute = currentEntry?.destination?.route ?: Screen.Home.route

  Scaffold(
    topBar = {
      TopAppBar(
        title = { Text("QuoteDaily") },
        colors = TopAppBarDefaults.topAppBarColors(
          containerColor = MaterialTheme.colorScheme.primary,
          titleContentColor = MaterialTheme.colorScheme.onPrimary,
        ),
      )
    },
    snackbarHost = { SnackbarHost(snackbarHostState) },
    bottomBar = {
      NavigationBar {
        BOTTOM_TABS.forEach { tab ->
          NavigationBarItem(
            selected = currentRoute == tab.route,
            onClick = {
              navController.navigate(tab.route) {
                popUpTo(Screen.Home.route) { saveState = true }
                launchSingleTop = true
                restoreState = true
              }
            },
            icon = { Icon(tab.icon, contentDescription = tab.label) },
            label = { Text(tab.label) },
          )
        }
      }
    },
  ) { innerPadding ->
    NavHost(
      navController = navController,
      startDestination = Screen.Home.route,
      modifier = Modifier.padding(innerPadding),
    ) {
      composable(Screen.Home.route) {
        HomeScreen(
          uiState = uiState,
          onRefresh = viewModel::refreshAll,
          onNavigateDaily = { navController.navigate(Screen.Daily.route) },
          onNavigateRedeemed = { navController.navigate(Screen.Redeemed.route) },
          onNavigateRedeemCode = { navController.navigate(Screen.Redeem.route) },
          onNavigateProfile = { navController.navigate(Screen.Profile.route) },
          onAccessQuote = viewModel::accessDailyQuote,
          onToggleFavorite = viewModel::toggleFavorite,
        )
      }
      composable(Screen.Daily.route) {
        DailyQuotesScreen(
          uiState = uiState,
          onAccessQuote = viewModel::accessDailyQuote,
          onToggleFavorite = viewModel::toggleFavorite,
          onGoToRedeemed = { navController.navigate(Screen.Redeemed.route) },
        )
      }
      composable(Screen.Redeemed.route) {
        RedeemedQuotesScreen(
          uiState = uiState,
          onGenerateRedeemed = viewModel::generateRedeemedQuote,
          onToggleFavorite = viewModel::toggleFavorite,
          onGoToRedeemCode = { navController.navigate(Screen.Redeem.route) },
        )
      }
      composable(Screen.Redeem.route) {
        RedeemCodeScreen(
          uiState = uiState,
          onRedeemCode = viewModel::redeemCode,
          onSubmitRedeemRequest = viewModel::submitRedeemRequest,
        )
      }
      composable(Screen.Profile.route) {
        ProfileScreen(
          uiState = uiState,
          onUpdateProfile = viewModel::updateProfile,
          onSaveNotificationPrefs = viewModel::updateNotificationPreferences,
          onLogout = viewModel::logout,
        )
      }
    }
  }
}
