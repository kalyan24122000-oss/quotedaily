package com.quotedaily.app.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

val BrandBlue = Color(0xFF1D4ED8)
val BrandBlueDark = Color(0xFF1E3A8A)
val BrandBlueSoft = Color(0xFFEFF6FF)
val SurfaceWhite = Color(0xFFFFFFFF)
val BackgroundLight = Color(0xFFF4F7FB)
val TextPrimary = Color(0xFF0F172A)
val TextSecondary = Color(0xFF64748B)
val SuccessGreen = Color(0xFF16A34A)

private val QuoteDailyColorScheme = lightColorScheme(
  primary = BrandBlue,
  onPrimary = Color.White,
  primaryContainer = BrandBlueSoft,
  onPrimaryContainer = BrandBlueDark,
  secondary = Color(0xFF2563EB),
  onSecondary = Color.White,
  background = BackgroundLight,
  onBackground = TextPrimary,
  surface = SurfaceWhite,
  onSurface = TextPrimary,
  surfaceVariant = Color(0xFFE2E8F0),
  onSurfaceVariant = TextSecondary,
)

private val QuoteDailyTypography = Typography(
  headlineMedium = TextStyle(fontSize = 24.sp, fontWeight = FontWeight.Bold, color = TextPrimary),
  titleLarge = TextStyle(fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = TextPrimary),
  titleMedium = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.SemiBold, color = TextPrimary),
  bodyLarge = TextStyle(fontSize = 16.sp, lineHeight = 24.sp, fontFamily = FontFamily.Serif),
  bodyMedium = TextStyle(fontSize = 14.sp, lineHeight = 20.sp, color = TextSecondary),
  labelMedium = TextStyle(fontSize = 12.sp, fontWeight = FontWeight.SemiBold),
)

@Composable
fun QuoteDailyTheme(content: @Composable () -> Unit) {
  MaterialTheme(
    colorScheme = QuoteDailyColorScheme,
    typography = QuoteDailyTypography,
    content = content,
  )
}
