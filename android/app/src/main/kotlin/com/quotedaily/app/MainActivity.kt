package com.quotedaily.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.lifecycle.viewmodel.compose.viewModel
import com.quotedaily.app.ui.navigation.QuoteDailyNavGraph
import com.quotedaily.app.ui.theme.QuoteDailyTheme
import com.quotedaily.app.ui.viewmodel.QuoteDailyViewModel
import com.quotedaily.app.ui.viewmodel.QuoteDailyViewModelFactory

class MainActivity : ComponentActivity() {
  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    enableEdgeToEdge()
    val app = application as QuoteDailyApp
    val factory = QuoteDailyViewModelFactory(applicationContext, app.repository)

    setContent {
      QuoteDailyTheme {
        val viewModel: QuoteDailyViewModel = viewModel(factory = factory)
        QuoteDailyNavGraph(viewModel = viewModel)
      }
    }
  }
}
