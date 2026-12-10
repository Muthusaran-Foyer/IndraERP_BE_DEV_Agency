from django.db import models

# Create your models here.

class RevenueForecast(models.Model):
    """
    Stores ML-generated revenue forecasts for each model type.

    IMPORTANT — model_accuracy_percent stores MAPE (Mean Absolute Percentage Error).
    MAPE is lower-is-better (0% = perfect, 100%+ = terrible).
    Accuracy % = 100 - MAPE.  Never store raw accuracy here — always store MAPE.
    The API layers compute `accuracy_percent = max(0, round(100 - mape, 2))` on read.
    """
    # org_id = models.IntegerField(null=True, blank=True)  # com_key; null = all-orgs combined forecast
    forecast_month = models.DateField()                  # first day of the month being forecasted
    predicted_revenue = models.DecimalField(max_digits=18, decimal_places=2)
    predicted_growth_percent = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    model_used = models.CharField(max_length=50, default='linear_regression')
    # Stores backtested MAPE percent (lower = better). Accuracy = 100 - this value.
    model_accuracy_percent = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'Tbl_RevenueForecast'
        unique_together = ('forecast_month', 'model_used')
        verbose_name = 'RevenueForecast'
        verbose_name_plural = 'RevenueForecasts'

    def __str__(self):
        return f'{self.model_used} - {self.forecast_month}'
