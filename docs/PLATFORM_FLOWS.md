# Checkout flows per platform (updated 9 Dec 2026)

Superseded by [STORE_INTEGRATIONS.md](STORE_INTEGRATIONS.md), which describes every store's cart, GST, payment
methods, final steps, order numbers, tracking and cancel flow as implemented and run live on 8–9 Dec 2026.

Summary of the final step the approval guard holds, per store and method:

| Store | COD | UPI | Net banking | Cards |
|---|---|---|---|---|
| Amazon | Place your order | Pay with UPI (Scan and Pay) | Pay with Net Banking | card form (OTP by person) |
| Flipkart | Place Order | Show QR code | Pay ₹… | card form |
| JioMart | Pay cash on delivery (cart) / payment page | Generate QR code | Pay ₹… | card form |
| Croma | – | Generate QR Code | bank tile (confirm_final) | card form |
| Reliance Digital | – (low-value items) | Pay Now → QR | Pay Now → bank | Pay Now → card form |
