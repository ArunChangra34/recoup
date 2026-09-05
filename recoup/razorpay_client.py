"""
Razorpay API Client for live test-mode actions.
"""
import os
import requests
from typing import Dict, Any

class RazorpayClient:
    def __init__(self):
        self.key_id = os.getenv("RAZORPAY_KEY_ID", "")
        self.key_secret = os.getenv("RAZORPAY_KEY_SECRET", "")
        self.is_live_configured = bool(self.key_id and self.key_secret and self.key_id != "your_razorpay_key_id_here")

    def create_payment_link(self, amount_paise: int, description: str, customer_id: str) -> Dict[str, Any]:
        if not self.is_live_configured:
            # Fallback mock response for Phase 7
            return {
                "id": "plink_test_mock12345",
                "amount": amount_paise,
                "currency": "INR",
                "status": "created",
                "short_url": f"https://rzp.io/i/mock_{amount_paise}",
                "mode": "mocked",
                "note": "Razorpay test mode keys missing in .env. Returning simulated link."
            }

        url = "https://api.razorpay.com/v1/payment_links"
        payload = {
            "amount": amount_paise,
            "currency": "INR",
            "accept_partial": False,
            "description": description,
            "customer": {
                "name": f"Customer {customer_id}",
                "contact": "+919999999999",
                "email": f"{customer_id}@example.com"
            },
            "notify": {"sms": False, "email": False},
            "reminder_enable": True
        }
        
        res = requests.post(url, json=payload, auth=(self.key_id, self.key_secret))
        if res.status_code == 200 or res.status_code == 201:
            data = res.json()
            data["mode"] = "live_test"
            return data
        else:
            return {
                "error": True,
                "status_code": res.status_code,
                "message": res.text,
                "mode": "live_test_error"
            }
