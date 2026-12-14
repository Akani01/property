from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('emailapp', '0001_initial')]
    operations = [
        migrations.CreateModel(
            name='EmailDelivery',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('recipient_email', models.EmailField(max_length=254)),
                ('status', models.CharField(choices=[('sent', 'Sent'), ('failed', 'Failed')], max_length=10)),
                ('error_message', models.TextField(blank=True)),
                ('sent_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('campaign', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='deliveries', to='emailapp.emailcampaign')),
                ('subscriber', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='deliveries', to='emailapp.emailsubscriber')),
            ],
            options={'ordering': ['-created_at']},
        ),
        migrations.AddIndex(model_name='emaildelivery', index=models.Index(fields=['campaign', 'status'], name='emailapp_campaign_status')),
        migrations.AddIndex(model_name='emaildelivery', index=models.Index(fields=['created_at'], name='emailapp_delivery_created')),
    ]
