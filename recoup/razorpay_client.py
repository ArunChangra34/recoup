"""
Razorpay API Client for live test-mode and simulated recovery actions.
Safe for production deployment: timeouts, input validation, never exposes secret keys.
"""
import os
import requests
from typing import Dict, Any

class RazorpayClient:
    MAX_AMOUNT_PAISE = 100_000_000 # ₹10,00,000 max sane threshold

    def __init__(self):
        self.key_id = os.getenv("RAZORPAY_KEY_ID", "").strip()
        self.key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
        # Only live if both keys set and not placeholder
        self.is_test_configured = bool(
            self.key_id 
            and self.key_secret 
            and "your_razorpay" not in self.key_id
        )

    def create_payment_link(self, amount_paise: int, description: str, customer_id: str = "cust_recovery") -> Dict[str, Any]:
        """
        Creates a payment link. If keys are not configured, returns a simulated link.
        Validates amount and uses a strict 10 second timeout on network requests.
        """
        if not isinstance(amount_paise, int) or amount_paise <= 0:
            raise ValueError("Amount must be a positive integer in paise")
        if amount_paise > self.MAX_AMOUNT_PAISE:
            raise ValueError(f"Amount exceeds maximum threshold of ₹{self.MAX_AMOUNT_PAISE / 100:,.2f}")

        if not self.is_test_configured:
            # Simulated link
            return {
                "id": f"plink_sim_{amount_paise}",
                "amount": amount_paise,
                "currency": "INR",
                "status": "created",
                "short_url": f"https://rzp.io/i/simulated_{amount_paise}",
                "mode": "mocked",
                "note": "Simulated (no Razorpay keys configured)"
            }

        url = "https://api.razorpay.com/v1/payment_links"
        payload = {
            "amount": amount_paise,
            "currency": "INR",
            "accept_partial": False,
            "description": description[:250],
            "customer": {
                "name": f"Merchant Customer",
                "contact": "+919999999999",
                "email": f"{customer_id}@example.com"
            },
            "notify": {"sms": False, "email": False},
            "reminder_enable": True
        }
        
        try:
            res = requests.post(url, json=payload, auth=(self.key_id, self.key_secret), timeout=10)
            if res.status_code in (200, 201):
                data = res.json()
                return {
                    "id": data.get("id"),
                    "amount": data.get("amount", amount_paise),
                    "currency": "INR",
                    "status": "created",
                    "short_url": data.get("short_url", f"https://rzp.io/i/{data.get('id')}"),
                    "mode": "test",
                    "note": "Razorpay test mode link generated"
                }
            else:
                return {
                    "id": f"plink_err_{res.status_code}",
                    "amount": amount_paise,
                    "currency": "INR",
                    "status": "failed",
                    "short_url": None,
                    "mode": "test",
                    "note": f"Razorpay API error: {res.text[:200]}"
                }
        except Exception as e:
            return {
                "id": "plink_err_timeout",
                "amount": amount_paise,
                "currency": "INR",
                "status": "failed",
                "short_url": None,
                "mode": "test",
                "note": f"Connection error: {str(e)}"
            }
