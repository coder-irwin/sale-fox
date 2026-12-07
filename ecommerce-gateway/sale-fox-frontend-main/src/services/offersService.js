/**
 * Bank Offers & Cross-Platform Price Comparison Service
 * Provides authentic, platform-specific bank discounts, cashback, EMI offers,
 * and live price comparisons across JioMart, Reliance Digital, Flipkart, Amazon, and Croma.
 * Includes complete 50+ live Amazon bank offers and authentic multi-bank tiers.
 */

import { parsePriceNumber } from "./searchService.js";
import { HIDDEN_STORES } from "./scrapersConfig.js";

// Platform-specific bank offers definitions
export const PLATFORM_BANK_OFFERS = {
  jiomart: [
    {
        "id": "jm_sbi_prime",
        "offerNumber": 1,
        "bank": "SBI",
        "bankIcon": "\ud83c\udfe6",
        "title": "Reliance SBI PRIME Card Offer",
        "tag": "BEST OFFER",
        "tagColor": "#0078ad",
        "discountType": "percentage",
        "discountPercent": 5,
        "discountAmount": 0,
        "maxDiscount": 1000,
        "minOrder": 5000,
        "emiType": "Card",
        "description": "5% Cashback up to Rs. 1000 On Reliance SBI Card. T&C Apply",
        "terms": "Valid on Reliance SBI PRIME Credit Card transactions. Minimum transaction value \u20b95,000. Maximum cashback \u20b91,000 per card during offer period."
    },
    {
        "id": "jm_sbi_std",
        "offerNumber": 2,
        "bank": "SBI",
        "bankIcon": "\ud83d\udcb3",
        "title": "Reliance SBI Card Instant Savings",
        "tag": "INSTANT OFF",
        "tagColor": "#2563eb",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 250,
        "maxDiscount": 0,
        "minOrder": 2500,
        "emiType": "Non-EMI",
        "description": "Flat \u20b9250 Instant Discount on Reliance SBI Credit Card swipe.",
        "terms": "Valid on all Reliance SBI Credit Cards. Instant discount applied at final checkout payment page."
    },
    {
        "id": "jm_idbi",
        "offerNumber": 3,
        "bank": "IDBI",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "IDBI Bank Credit Card Offer",
        "tag": "POPULAR",
        "tagColor": "#059669",
        "discountType": "percentage",
        "discountPercent": 10,
        "discountAmount": 0,
        "maxDiscount": 750,
        "minOrder": 3000,
        "emiType": "Card",
        "description": "10% Instant Discount up to \u20b9750 on IDBI Bank Credit Cards.",
        "terms": "Offer valid once per user per month. Minimum cart value \u20b93,000."
    },
    {
        "id": "jm_bob_emi",
        "offerNumber": 4,
        "bank": "BOB",
        "bankIcon": "\ud83c\udfe6",
        "title": "Bank of Baroda Credit Card EMI",
        "tag": "EMI SPECIAL",
        "tagColor": "#d97706",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1500,
        "maxDiscount": 0,
        "minOrder": 15000,
        "emiType": "EMI",
        "description": "Flat \u20b91,500 Instant Discount on Bank of Baroda Credit Card EMI (6+ months).",
        "terms": "Applicable on EMI tenures of 6, 9, 12, or 24 months. Minimum transaction value \u20b915,000."
    },
    {
        "id": "jm_icici_net",
        "offerNumber": 5,
        "bank": "ICICI",
        "bankIcon": "\ud83c\udfe6",
        "title": "ICICI Bank Instant Discount",
        "tag": "INSTANT OFF",
        "tagColor": "#c2410c",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1000,
        "maxDiscount": 0,
        "minOrder": 10000,
        "emiType": "Non-EMI",
        "description": "Flat \u20b91,000 Instant Discount on ICICI Bank Credit Card transactions.",
        "terms": "Valid on purchases above \u20b910,000. Once per cardholder per month."
    },
    {
        "id": "jm_axis_festive",
        "offerNumber": 6,
        "bank": "Axis Bank",
        "bankIcon": "\ud83d\udcb3",
        "title": "Axis Bank Cards Offer",
        "tag": "FESTIVE DEAL",
        "tagColor": "#991b1b",
        "discountType": "percentage",
        "discountPercent": 10,
        "discountAmount": 0,
        "maxDiscount": 1250,
        "minOrder": 7500,
        "emiType": "Card",
        "description": "10% Instant Discount up to \u20b91,250 on Axis Bank Credit & Debit Cards.",
        "terms": "Valid across mobile handsets on JioMart. Minimum purchase \u20b97,500."
    },
    {
        "id": "jm_kotak_emi",
        "offerNumber": 7,
        "bank": "Kotak",
        "bankIcon": "\ud83c\udfe6",
        "title": "Kotak Mahindra EMI Discount",
        "tag": "EMI SPECIAL",
        "tagColor": "#dc2626",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1250,
        "maxDiscount": 0,
        "minOrder": 12000,
        "emiType": "EMI",
        "description": "Flat \u20b91,250 Instant Discount on Kotak Credit Card EMI transactions.",
        "terms": "Tenures: 3, 6, 9, 12 months. Minimum order \u20b912,000."
    },
    {
        "id": "jm_federal",
        "offerNumber": 8,
        "bank": "Federal Bank",
        "bankIcon": "\ud83d\udcb3",
        "title": "Federal Bank Debit Card Savings",
        "tag": "DEBIT CARD",
        "tagColor": "#047857",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 500,
        "maxDiscount": 0,
        "minOrder": 5000,
        "emiType": "Non-EMI",
        "description": "Flat \u20b9500 Instant Discount on Federal Bank Debit Cards.",
        "terms": "Valid on electronics and smartphone purchases above \u20b95,000."
    }
],
  reliance: [
    {
        "id": "rd_onecard",
        "offerNumber": 1,
        "bank": "OneCard",
        "bankIcon": "\ud83d\udcb3",
        "title": "OneCard Instant Cashback",
        "tag": "BEST OFFER",
        "tagColor": "#e42529",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1500,
        "maxDiscount": 0,
        "minOrder": 15000,
        "emiType": "Card",
        "description": "Flat \u20b91,500 Instant Discount on OneCard Credit Card full swipe or EMI.",
        "terms": "Valid on all purchases above \u20b915,000. Offer available both in-store and online at reliancedigital.in."
    },
    {
        "id": "rd_icici",
        "offerNumber": 2,
        "bank": "ICICI",
        "bankIcon": "\ud83c\udfe6",
        "title": "ICICI Bank Credit Card Discount",
        "tag": "INSTANT OFF",
        "tagColor": "#c2410c",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 2000,
        "maxDiscount": 0,
        "minOrder": 20000,
        "emiType": "Card",
        "description": "Flat \u20b92,000 Instant Discount on ICICI Bank Credit Card and EMI transactions.",
        "terms": "Minimum purchase \u20b920,000. Valid on major smartphone models and electronics."
    },
    {
        "id": "rd_hdfc_emi",
        "offerNumber": 3,
        "bank": "HDFC",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "HDFC Bank EasyEMI Offer",
        "tag": "NO COST EMI",
        "tagColor": "#1d4ed8",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1250,
        "maxDiscount": 0,
        "minOrder": 12000,
        "emiType": "EMI",
        "description": "Flat \u20b91,250 Instant Discount + Up to 6 Months No Cost EMI on HDFC Cards.",
        "terms": "Valid on HDFC Credit Card EMI tenures. Processing fee may apply as per bank policy."
    },
    {
        "id": "rd_points",
        "offerNumber": 4,
        "bank": "Reliance One",
        "bankIcon": "\u2b50",
        "title": "Reliance One Loyalty Rewards",
        "tag": "REWARDS",
        "tagColor": "#7c3aed",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 500,
        "maxDiscount": 0,
        "minOrder": 5000,
        "emiType": "Non-EMI",
        "description": "Earn up to 500 bonus Reliance One Loyalty points redeemable across Reliance retail.",
        "terms": "Points automatically credited to your registered mobile number upon order delivery."
    },
    {
        "id": "rd_sbi_emi",
        "offerNumber": 5,
        "bank": "SBI",
        "bankIcon": "\ud83c\udfe6",
        "title": "SBI Card Mega EMI Savings",
        "tag": "EMI SPECIAL",
        "tagColor": "#0284c7",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1500,
        "maxDiscount": 0,
        "minOrder": 25000,
        "emiType": "EMI",
        "description": "Flat \u20b91,500 Instant Discount on SBI Credit Card EMI on orders above \u20b925,000.",
        "terms": "Valid on 6 months and above EMI tenures."
    },
    {
        "id": "rd_kotak",
        "offerNumber": 6,
        "bank": "Kotak",
        "bankIcon": "\ud83c\udfe6",
        "title": "Kotak Bank Instant Off",
        "tag": "INSTANT OFF",
        "tagColor": "#dc2626",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1000,
        "maxDiscount": 0,
        "minOrder": 15000,
        "emiType": "Non-EMI",
        "description": "Flat \u20b91,000 Instant Discount on Kotak Bank Credit Card swipe.",
        "terms": "Minimum transaction value \u20b915,000 at Reliance Digital."
    },
    {
        "id": "rd_axis_emi",
        "offerNumber": 7,
        "bank": "Axis Bank",
        "bankIcon": "\ud83d\udcb3",
        "title": "Axis Bank EMI Savings",
        "tag": "EMI SPECIAL",
        "tagColor": "#991b1b",
        "discountType": "percentage",
        "discountPercent": 7.5,
        "discountAmount": 0,
        "maxDiscount": 2000,
        "minOrder": 15000,
        "emiType": "EMI",
        "description": "7.5% Instant Discount up to \u20b92,000 on Axis Bank Credit Card EMI.",
        "terms": "Valid on selected 5G smartphones and tablets."
    }
],
  flipkart: [
    {
        "id": "fk_axis",
        "offerNumber": 1,
        "bank": "Axis Bank",
        "bankIcon": "\ud83d\udcb3",
        "title": "Flipkart Axis Bank Credit Card",
        "tag": "BEST OFFER",
        "tagColor": "#2874F0",
        "discountType": "percentage",
        "discountPercent": 5,
        "discountAmount": 0,
        "maxDiscount": 2000,
        "minOrder": 1000,
        "emiType": "Card",
        "description": "5% Unlimited Cashback on Flipkart Axis Bank Credit Card.",
        "terms": "No minimum spend required. Cashback credited directly into credit card statement next billing cycle."
    },
    {
        "id": "fk_hdfc",
        "offerNumber": 2,
        "bank": "HDFC",
        "bankIcon": "\ud83c\udfe6",
        "title": "HDFC Bank Instant Discount",
        "tag": "INSTANT OFF",
        "tagColor": "#1e3a8a",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1500,
        "maxDiscount": 0,
        "minOrder": 15000,
        "emiType": "Non-EMI",
        "description": "Flat \u20b91,500 Instant Discount on HDFC Bank Credit Card non-EMI orders.",
        "terms": "Valid on mobile handsets above \u20b915,000. Available once per card per Flipkart account."
    },
    {
        "id": "fk_sbi_emi",
        "offerNumber": 3,
        "bank": "SBI",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "SBI Credit Card EMI Discount",
        "tag": "EMI SPECIAL",
        "tagColor": "#0284c7",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1250,
        "maxDiscount": 0,
        "minOrder": 10000,
        "emiType": "EMI",
        "description": "Flat \u20b91,250 Off on SBI Credit Card EMI transactions of 6 months and above.",
        "terms": "Minimum purchase \u20b910,000. Valid on select models marked with Flipkart Assured."
    },
    {
        "id": "fk_icici_cc",
        "offerNumber": 4,
        "bank": "ICICI",
        "bankIcon": "\ud83c\udfe6",
        "title": "ICICI Bank Cards Discount",
        "tag": "INSTANT OFF",
        "tagColor": "#ea580c",
        "discountType": "percentage",
        "discountPercent": 10,
        "discountAmount": 0,
        "maxDiscount": 1500,
        "minOrder": 10000,
        "emiType": "Card",
        "description": "10% Instant Discount up to \u20b91,500 on ICICI Bank Credit Cards.",
        "terms": "Valid on smartphones priced above \u20b910,000 on Flipkart."
    },
    {
        "id": "fk_kotak",
        "offerNumber": 5,
        "bank": "Kotak",
        "bankIcon": "\ud83c\udfe6",
        "title": "Kotak Mahindra Bank Offer",
        "tag": "POPULAR",
        "tagColor": "#dc2626",
        "discountType": "percentage",
        "discountPercent": 10,
        "discountAmount": 0,
        "maxDiscount": 1250,
        "minOrder": 12000,
        "emiType": "Card",
        "description": "10% Instant Discount up to \u20b91,250 on Kotak Bank Credit Cards.",
        "terms": "Minimum purchase \u20b912,000 on Flipkart."
    },
    {
        "id": "fk_idfc",
        "offerNumber": 6,
        "bank": "IDFC FIRST",
        "bankIcon": "\ud83c\udfe2",
        "title": "IDFC FIRST Bank Instant Off",
        "tag": "INSTANT OFF",
        "tagColor": "#b91c1c",
        "discountType": "percentage",
        "discountPercent": 10,
        "discountAmount": 0,
        "maxDiscount": 1000,
        "minOrder": 10000,
        "emiType": "EMI",
        "description": "10% Instant Discount up to \u20b91,000 on IDFC FIRST Bank Credit Card EMI.",
        "terms": "Applicable on EMI orders above \u20b910,000."
    },
    {
        "id": "fk_onecard",
        "offerNumber": 7,
        "bank": "OneCard",
        "bankIcon": "\ud83d\udcb3",
        "title": "OneCard Instant Savings",
        "tag": "POPULAR",
        "tagColor": "#e42529",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1000,
        "maxDiscount": 0,
        "minOrder": 15000,
        "emiType": "Non-EMI",
        "description": "Flat \u20b91,000 Instant Discount on OneCard Credit Card transactions.",
        "terms": "Valid on cart value of \u20b915,000 and above."
    },
    {
        "id": "fk_special_price",
        "offerNumber": 8,
        "bank": "Flipkart",
        "bankIcon": "\ud83c\udff7\ufe0f",
        "title": "Special Price Extra Discount",
        "tag": "DIRECT SAVINGS",
        "tagColor": "#16a34a",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1000,
        "maxDiscount": 0,
        "minOrder": 8000,
        "emiType": "Non-EMI",
        "description": "Extra \u20b91,000 off on select models (discount included in online pricing).",
        "terms": "Instant direct coupon applied automatically at checkout."
    }
],
  amazon: [
    {
        "id": "amz_icici_prime",
        "offerNumber": 0,
        "bank": "ICICI",
        "bankIcon": "\ud83d\udcb3",
        "title": "Amazon Pay ICICI Credit Card",
        "tag": "PRIME EXCLUSIVE",
        "tagColor": "#FF9900",
        "discountType": "percentage",
        "discountPercent": 5,
        "discountAmount": 0,
        "maxDiscount": 2500,
        "minOrder": 1000,
        "emiType": "Non-EMI",
        "description": "5% Unlimited Cashback for Amazon Prime members (3% for non-prime). No upper limit.",
        "terms": "Earn 5% back on Amazon.in as Amazon Pay balance with Amazon Pay ICICI Card."
    },
    {
        "id": "amz_live_offer_1",
        "offerNumber": 1,
        "bank": "SBI",
        "bankIcon": "\ud83c\udfe6",
        "title": "SBI \u20b9750 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#0284c7",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 750,
        "maxDiscount": 0,
        "minOrder": 34990,
        "emiType": "EMI",
        "description": "Additional flat INR 750 Instant Discount on SBI Credit Card EMI Trxn. Minimum purchase value INR 34990.00",
        "terms": "Valid on SBI cards. Minimum transaction value \u20b934,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_2",
        "offerNumber": 2,
        "bank": "SBI",
        "bankIcon": "\ud83c\udfe6",
        "title": "SBI \u20b91000 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#0284c7",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1000,
        "maxDiscount": 0,
        "minOrder": 49990,
        "emiType": "EMI",
        "description": "Additional flat INR 1000 Instant Discount on SBI Credit Card EMI Trxn. Minimum purchase value INR 49990.00",
        "terms": "Valid on SBI cards. Minimum transaction value \u20b949,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_3",
        "offerNumber": 3,
        "bank": "SBI",
        "bankIcon": "\ud83c\udfe6",
        "title": "SBI \u20b9500 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#0284c7",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 500,
        "maxDiscount": 0,
        "minOrder": 24990,
        "emiType": "EMI",
        "description": "Additional flat INR 500 Instant Discount on SBI Credit Card EMI Trxn. Minimum purchase value INR 24990.00",
        "terms": "Valid on SBI cards. Minimum transaction value \u20b924,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_4",
        "offerNumber": 4,
        "bank": "SBI",
        "bankIcon": "\ud83c\udfe6",
        "title": "SBI 10% Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#0284c7",
        "discountType": "percentage",
        "discountPercent": 10.0,
        "discountAmount": 0,
        "maxDiscount": 1000,
        "minOrder": 5000,
        "emiType": "EMI",
        "description": "10% Instant Discount up to INR 1000 on SBI Credit Card EMI Trxn. Minimum purchase value INR 5000.00",
        "terms": "Valid on SBI cards. Minimum transaction value \u20b95,000. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_5",
        "offerNumber": 5,
        "bank": "HDFC",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "HDFC \u20b9250 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#1d4ed8",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 250,
        "maxDiscount": 0,
        "minOrder": 15000,
        "emiType": "EMI",
        "description": "Additional flat INR 250 Instant Discount up to on HDFC Bank Credit Card 9 months and above EMI Trxn. Min purchase value INR 15000.00",
        "terms": "Valid on HDFC cards. Minimum transaction value \u20b915,000. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_6",
        "offerNumber": 6,
        "bank": "HDFC",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "HDFC \u20b91750 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#1d4ed8",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1750,
        "maxDiscount": 0,
        "minOrder": 50000,
        "emiType": "EMI",
        "description": "Additional flat INR 1750 Instant Discount on HDFC Bank Credit Card 6 month and above EMI Trxn. Min purchase value INR 50000.00",
        "terms": "Valid on HDFC cards. Minimum transaction value \u20b950,000. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_7",
        "offerNumber": 7,
        "bank": "HDFC",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "HDFC \u20b9250 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#1d4ed8",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 250,
        "maxDiscount": 0,
        "minOrder": 50000,
        "emiType": "EMI",
        "description": "Additional flat INR 250 Instant Discount on HDFC Bank Credit Card 9 month and above EMI Trxn. Min purchase value INR 50000.00",
        "terms": "Valid on HDFC cards. Minimum transaction value \u20b950,000. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_8",
        "offerNumber": 8,
        "bank": "HDFC",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "HDFC \u20b91250 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#1d4ed8",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1250,
        "maxDiscount": 0,
        "minOrder": 15000,
        "emiType": "EMI",
        "description": "Flat Instant Discount up to INR 1250 on HDFC Bank Credit Card 6 month and above EMI Trxn. Min purchase value INR 15000.00",
        "terms": "Valid on HDFC cards. Minimum transaction value \u20b915,000. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_9",
        "offerNumber": 9,
        "bank": "HDFC",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "HDFC \u20b9250 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#1d4ed8",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 250,
        "maxDiscount": 0,
        "minOrder": 50000,
        "emiType": "EMI",
        "description": "Additional flat INR 250 Instant Discount on HDFC Bank Credit Card 12 month and above EMI Trxn. Min purchase value INR 50000.00",
        "terms": "Valid on HDFC cards. Minimum transaction value \u20b950,000. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_10",
        "offerNumber": 10,
        "bank": "HDFC",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "HDFC \u20b9250 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#1d4ed8",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 250,
        "maxDiscount": 0,
        "minOrder": 15000,
        "emiType": "EMI",
        "description": "Additional flat INR 250 Instant Discount on HDFC Bank Credit Card 12 month and above EMI Trxn. Min purchase value INR 15000.00",
        "terms": "Valid on HDFC cards. Minimum transaction value \u20b915,000. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_11",
        "offerNumber": 11,
        "bank": "IDFC FIRST",
        "bankIcon": "\ud83c\udfe2",
        "title": "IDFC FIRST 10% Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#b91c1c",
        "discountType": "percentage",
        "discountPercent": 10.0,
        "discountAmount": 0,
        "maxDiscount": 1000,
        "minOrder": 10000,
        "emiType": "EMI",
        "description": "10% Instant Discount up to INR 1000 on IDFC FIRST Bank Credit Card EMI Trxn. Minimum purchase value INR 10000.00",
        "terms": "Valid on IDFC FIRST cards. Minimum transaction value \u20b910,000. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_12",
        "offerNumber": 12,
        "bank": "Axis Bank",
        "bankIcon": "\ud83d\udcb3",
        "title": "Axis Bank \u20b91250 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#991b1b",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1250,
        "maxDiscount": 0,
        "minOrder": 44990,
        "emiType": "EMI",
        "description": "Additional flat INR 1250 Instant Discount on Axis Bank Credit Card EMI Trxn. Min purchase value INR 44990.00",
        "terms": "Valid on Axis Bank cards. Minimum transaction value \u20b944,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_13",
        "offerNumber": 13,
        "bank": "Axis Bank",
        "bankIcon": "\ud83d\udcb3",
        "title": "Axis Bank \u20b9500 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#991b1b",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 500,
        "maxDiscount": 0,
        "minOrder": 24990,
        "emiType": "EMI",
        "description": "Additional flat INR 500 Instant Discount on Axis Bank Credit Card EMI Trxn. Min purchase value INR 24990.00",
        "terms": "Valid on Axis Bank cards. Minimum transaction value \u20b924,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_14",
        "offerNumber": 14,
        "bank": "Axis Bank",
        "bankIcon": "\ud83d\udcb3",
        "title": "Axis Bank \u20b9250 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#991b1b",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 250,
        "maxDiscount": 0,
        "minOrder": 19990,
        "emiType": "EMI",
        "description": "Additional flat INR 250 Instant Discount on Axis Bank Credit Card EMI Trxn. Min purchase value INR 19990.00",
        "terms": "Valid on Axis Bank cards. Minimum transaction value \u20b919,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_15",
        "offerNumber": 15,
        "bank": "J&K Bank",
        "bankIcon": "\ud83d\udcb3",
        "title": "J&K Bank 10% Off",
        "tag": "SUPER DEAL",
        "tagColor": "#0f766e",
        "discountType": "percentage",
        "discountPercent": 10.0,
        "discountAmount": 0,
        "maxDiscount": 1000,
        "minOrder": 5000,
        "emiType": "Non-EMI",
        "description": "10% Instant Discount up to INR 1000 on J and K Mastercard Credit Card Non-EMI Trnxs. Minimum purchase value INR 5000.00",
        "terms": "Valid on J&K Bank cards. Minimum transaction value \u20b95,000. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_16",
        "offerNumber": 16,
        "bank": "IndusInd",
        "bankIcon": "\ud83d\udcb3",
        "title": "IndusInd 10% Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#831843",
        "discountType": "percentage",
        "discountPercent": 10.0,
        "discountAmount": 0,
        "maxDiscount": 1000,
        "minOrder": 5000,
        "emiType": "EMI",
        "description": "10% Instant Discount up to INR 1000 on IndusInd Bank Credit Card EMI Trxn. Minimum purchase value INR 5000.00",
        "terms": "Valid on IndusInd cards. Minimum transaction value \u20b95,000. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_17",
        "offerNumber": 17,
        "bank": "Axis Bank",
        "bankIcon": "\ud83d\udcb3",
        "title": "Axis Bank 10% Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#991b1b",
        "discountType": "percentage",
        "discountPercent": 10.0,
        "discountAmount": 0,
        "maxDiscount": 1250,
        "minOrder": 4990,
        "emiType": "EMI",
        "description": "10% Instant Discount up to INR 1250 on Axis Bank Credit Card EMI Trxn. Minimum purchase value INR 4990.00",
        "terms": "Valid on Axis Bank cards. Minimum transaction value \u20b94,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_18",
        "offerNumber": 18,
        "bank": "RBL Bank",
        "bankIcon": "\ud83d\udcb3",
        "title": "RBL Bank 10% Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#4338ca",
        "discountType": "percentage",
        "discountPercent": 10.0,
        "discountAmount": 0,
        "maxDiscount": 750,
        "minOrder": 7490,
        "emiType": "EMI",
        "description": "10% Instant Discount up to INR 750 on RBL Bank Credit Card EMI Trxn. Minimum purchase value INR 7490.00",
        "terms": "Valid on RBL Bank cards. Minimum transaction value \u20b97,490. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_19",
        "offerNumber": 19,
        "bank": "PNB",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "PNB 10% Off",
        "tag": "SUPER DEAL",
        "tagColor": "#c2410c",
        "discountType": "percentage",
        "discountPercent": 10.0,
        "discountAmount": 0,
        "maxDiscount": 1000,
        "minOrder": 5000,
        "emiType": "Non-EMI",
        "description": "10% Instant Discount up to INR 1000 on PNB Mastercard Debit Card Non-EMI Trxn. Minimum purchase value INR 5000.00",
        "terms": "Valid on PNB cards. Minimum transaction value \u20b95,000. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_20",
        "offerNumber": 20,
        "bank": "PNB",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "PNB 7% Off",
        "tag": "PREMIUM CARD",
        "tagColor": "#c2410c",
        "discountType": "percentage",
        "discountPercent": 7.0,
        "discountAmount": 0,
        "maxDiscount": 750,
        "minOrder": 4990,
        "emiType": "Non-EMI",
        "description": "7% Instant Discount up to INR 750 on PNB LUXURA Credit Card Non-EMI Trxn. Minimum purchase value INR 4990.00",
        "terms": "Valid on PNB cards. Minimum transaction value \u20b94,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_21",
        "offerNumber": 21,
        "bank": "Kotak",
        "bankIcon": "\ud83c\udfe6",
        "title": "Kotak 7.5% Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#dc2626",
        "discountType": "percentage",
        "discountPercent": 7.5,
        "discountAmount": 0,
        "maxDiscount": 1000,
        "minOrder": 10000,
        "emiType": "EMI",
        "description": "7.5% Instant Discount up to INR 1000 on Kotak Bank Credit Card EMI Trxn. Minimum purchase value INR 10000.00",
        "terms": "Valid on Kotak cards. Minimum transaction value \u20b910,000. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_22",
        "offerNumber": 22,
        "bank": "IndusInd",
        "bankIcon": "\ud83d\udcb3",
        "title": "IndusInd \u20b9750 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#831843",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 750,
        "maxDiscount": 0,
        "minOrder": 34990,
        "emiType": "EMI",
        "description": "Additional INR 750 Instant Discount on IndusInd Bank Credit Card EMI Trxn. Minimum purchase value INR 34990.00",
        "terms": "Valid on IndusInd cards. Minimum transaction value \u20b934,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_23",
        "offerNumber": 23,
        "bank": "PNB",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "PNB 7% Off",
        "tag": "INSTANT OFF",
        "tagColor": "#c2410c",
        "discountType": "percentage",
        "discountPercent": 7.0,
        "discountAmount": 0,
        "maxDiscount": 600,
        "minOrder": 4990,
        "emiType": "Non-EMI",
        "description": "7% Instant Discount up to INR 600 on Punjab National Bank Credit Card Non-EMI Trxn. Minimum purchase value INR 4990.00",
        "terms": "Valid on PNB cards. Minimum transaction value \u20b94,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_24",
        "offerNumber": 24,
        "bank": "PNB",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "PNB \u20b9750 Off",
        "tag": "PREMIUM CARD",
        "tagColor": "#c2410c",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 750,
        "maxDiscount": 0,
        "minOrder": 14990,
        "emiType": "Non-EMI",
        "description": "Additional flat INR 750 Instant Discount on PNB LUXURA Credit Card on Non-EMI Trxn. Min purchase value INR 14990.00",
        "terms": "Valid on PNB cards. Minimum transaction value \u20b914,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_25",
        "offerNumber": 25,
        "bank": "PNB",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "PNB \u20b92000 Off",
        "tag": "SUPER DEAL",
        "tagColor": "#c2410c",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 2000,
        "maxDiscount": 0,
        "minOrder": 49990,
        "emiType": "Non-EMI",
        "description": "Additional flat INR 2000 Instant Discount on PNB Bank Credit Card on Non-EMI Trxn. Min purchase value INR 49990.00",
        "terms": "Valid on PNB cards. Minimum transaction value \u20b949,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_26",
        "offerNumber": 26,
        "bank": "Indian Bank",
        "bankIcon": "\ud83c\udfe6",
        "title": "Indian Bank 10% Off",
        "tag": "SUPER DEAL",
        "tagColor": "#15803d",
        "discountType": "percentage",
        "discountPercent": 10.0,
        "discountAmount": 0,
        "maxDiscount": 2000,
        "minOrder": 4999,
        "emiType": "Card",
        "description": "10% Instant Discount up to INR 2000 on Indian Bank Credit Card Trxn. Minimum purchase value INR 4999.00",
        "terms": "Valid on Indian Bank cards. Minimum transaction value \u20b94,999. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_27",
        "offerNumber": 27,
        "bank": "IndusInd",
        "bankIcon": "\ud83d\udcb3",
        "title": "IndusInd \u20b91000 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#831843",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1000,
        "maxDiscount": 0,
        "minOrder": 49990,
        "emiType": "EMI",
        "description": "Additional INR 1000 Instant Discount on IndusInd Bank Credit Card EMI Trxn. Minimum purchase value INR 49990.00",
        "terms": "Valid on IndusInd cards. Minimum transaction value \u20b949,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_28",
        "offerNumber": 28,
        "bank": "PNB",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "PNB \u20b91000 Off",
        "tag": "INSTANT OFF",
        "tagColor": "#c2410c",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1000,
        "maxDiscount": 0,
        "minOrder": 24990,
        "emiType": "Non-EMI",
        "description": "Additional flat INR 1000 Instant Discount on PNB Bank Credit Card on Non-EMI Trxn. Min purchase value INR 24990.00",
        "terms": "Valid on PNB cards. Minimum transaction value \u20b924,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_29",
        "offerNumber": 29,
        "bank": "Indian Bank",
        "bankIcon": "\ud83c\udfe6",
        "title": "Indian Bank \u20b91000 Off",
        "tag": "INSTANT OFF",
        "tagColor": "#15803d",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1000,
        "maxDiscount": 0,
        "minOrder": 54990,
        "emiType": "Card",
        "description": "Additional up to INR 1000 Instant Discount on Indian Bank Credit Card Trxn. Minimum purchase value INR 54990.00",
        "terms": "Valid on Indian Bank cards. Minimum transaction value \u20b954,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_30",
        "offerNumber": 30,
        "bank": "Indian Bank",
        "bankIcon": "\ud83c\udfe6",
        "title": "Indian Bank \u20b91000 Off",
        "tag": "INSTANT OFF",
        "tagColor": "#15803d",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1000,
        "maxDiscount": 0,
        "minOrder": 39990,
        "emiType": "Card",
        "description": "Additional up to INR 1000 Instant Discount on Indian Bank Credit Card Trxn. Minimum purchase value INR 39990.00",
        "terms": "Valid on Indian Bank cards. Minimum transaction value \u20b939,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_31",
        "offerNumber": 31,
        "bank": "Indian Bank",
        "bankIcon": "\ud83c\udfe6",
        "title": "Indian Bank \u20b91000 Off",
        "tag": "INSTANT OFF",
        "tagColor": "#15803d",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1000,
        "maxDiscount": 0,
        "minOrder": 49990,
        "emiType": "Card",
        "description": "Additional Flat INR 1000 Instant Discount on Indian Bank Credit Card Trxn. Minimum purchase value INR 49990.00",
        "terms": "Valid on Indian Bank cards. Minimum transaction value \u20b949,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_32",
        "offerNumber": 32,
        "bank": "PNB",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "PNB \u20b9600 Off",
        "tag": "INSTANT OFF",
        "tagColor": "#c2410c",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 600,
        "maxDiscount": 0,
        "minOrder": 14990,
        "emiType": "Non-EMI",
        "description": "Additional flat INR 600 Instant Discount on PNB Bank Credit Card on Non-EMI Trxn. Min purchase value INR 14990.00",
        "terms": "Valid on PNB cards. Minimum transaction value \u20b914,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_33",
        "offerNumber": 33,
        "bank": "Indian Bank",
        "bankIcon": "\ud83c\udfe6",
        "title": "Indian Bank \u20b91500 Off",
        "tag": "SUPER DEAL",
        "tagColor": "#15803d",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1500,
        "maxDiscount": 0,
        "minOrder": 69990,
        "emiType": "Card",
        "description": "Additional Flat INR 1500 Instant Discount on Indian Bank Credit Card Trxn. Minimum purchase value INR 69990.00",
        "terms": "Valid on Indian Bank cards. Minimum transaction value \u20b969,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_34",
        "offerNumber": 34,
        "bank": "Indian Bank",
        "bankIcon": "\ud83c\udfe6",
        "title": "Indian Bank \u20b91500 Off",
        "tag": "SUPER DEAL",
        "tagColor": "#15803d",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1500,
        "maxDiscount": 0,
        "minOrder": 84990,
        "emiType": "Card",
        "description": "Additional Flat INR 1500 Instant Discount on Indian Bank Credit Card Trxn. Minimum purchase value INR 84990.00",
        "terms": "Valid on Indian Bank cards. Minimum transaction value \u20b984,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_35",
        "offerNumber": 35,
        "bank": "PNB",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "PNB \u20b92500 Off",
        "tag": "PREMIUM CARD",
        "tagColor": "#c2410c",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 2500,
        "maxDiscount": 0,
        "minOrder": 49990,
        "emiType": "Non-EMI",
        "description": "Additional flat INR 2500 Instant Discount on PNB LUXURA Credit Card on Non-EMI Trxn. Min purchase value INR 49990.00",
        "terms": "Valid on PNB cards. Minimum transaction value \u20b949,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_36",
        "offerNumber": 36,
        "bank": "PNB",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "PNB \u20b91250 Off",
        "tag": "PREMIUM CARD",
        "tagColor": "#c2410c",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1250,
        "maxDiscount": 0,
        "minOrder": 24990,
        "emiType": "Non-EMI",
        "description": "Additional flat INR 1250 Instant Discount on PNB LUXURA Credit Card on Non-EMI Trxn. Min purchase value INR 24990.00",
        "terms": "Valid on PNB cards. Minimum transaction value \u20b924,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_37",
        "offerNumber": 37,
        "bank": "IndusInd",
        "bankIcon": "\ud83d\udcb3",
        "title": "IndusInd \u20b9500 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#831843",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 500,
        "maxDiscount": 0,
        "minOrder": 24990,
        "emiType": "EMI",
        "description": "Additional INR 500 Instant Discount on IndusInd Bank Credit Card EMI Trxn. Minimum purchase value INR 24990.00",
        "terms": "Valid on IndusInd cards. Minimum transaction value \u20b924,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_38",
        "offerNumber": 38,
        "bank": "Kotak",
        "bankIcon": "\ud83c\udfe6",
        "title": "Kotak \u20b9500 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#dc2626",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 500,
        "maxDiscount": 0,
        "minOrder": 24990,
        "emiType": "EMI",
        "description": "Additional INR 500 Instant Discount on Kotak Bank Credit Card on 6 months and above EMI Trxn. Minimum purchase value INR 24990.00",
        "terms": "Valid on Kotak cards. Minimum transaction value \u20b924,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_39",
        "offerNumber": 39,
        "bank": "Indian Bank",
        "bankIcon": "\ud83c\udfe6",
        "title": "Indian Bank \u20b9500 Off",
        "tag": "INSTANT OFF",
        "tagColor": "#15803d",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 500,
        "maxDiscount": 0,
        "minOrder": 24990,
        "emiType": "Card",
        "description": "Additional up to INR 500 Instant Discount on Indian Bank Credit Card Trxn. Minimum purchase value INR 24990.00",
        "terms": "Valid on Indian Bank cards. Minimum transaction value \u20b924,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_40",
        "offerNumber": 40,
        "bank": "Indian Bank",
        "bankIcon": "\ud83c\udfe6",
        "title": "Indian Bank \u20b9500 Off",
        "tag": "INSTANT OFF",
        "tagColor": "#15803d",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 500,
        "maxDiscount": 0,
        "minOrder": 34990,
        "emiType": "Card",
        "description": "Additional Flat INR 500 Instant Discount on Indian Bank Credit Card Trxn. Minimum purchase value INR 34990.00",
        "terms": "Valid on Indian Bank cards. Minimum transaction value \u20b934,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_41",
        "offerNumber": 41,
        "bank": "RBL Bank",
        "bankIcon": "\ud83d\udcb3",
        "title": "RBL Bank \u20b9500 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#4338ca",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 500,
        "maxDiscount": 0,
        "minOrder": 24990,
        "emiType": "EMI",
        "description": "Additional Flat INR 500 Instant Discount on RBL Bank Credit Card EMI Trxn. Minimum purchase value INR 24990.00",
        "terms": "Valid on RBL Bank cards. Minimum transaction value \u20b924,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_42",
        "offerNumber": 42,
        "bank": "Federal Bank",
        "bankIcon": "\ud83d\udcb3",
        "title": "Federal Bank 5% Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#047857",
        "discountType": "percentage",
        "discountPercent": 5.0,
        "discountAmount": 0,
        "maxDiscount": 1500,
        "minOrder": 10000,
        "emiType": "EMI",
        "description": "5% Instant Discount up to INR 1500 on Scapia Federal Bank Credit Card EMI Trnxs. Min purchase value INR 10000.00",
        "terms": "Valid on Federal Bank cards. Minimum transaction value \u20b910,000. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_43",
        "offerNumber": 43,
        "bank": "Indian Bank",
        "bankIcon": "\ud83c\udfe6",
        "title": "Indian Bank \u20b9250 Off",
        "tag": "INSTANT OFF",
        "tagColor": "#15803d",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 250,
        "maxDiscount": 0,
        "minOrder": 17490,
        "emiType": "Card",
        "description": "Additional Flat INR 250 Instant Discount on Indian Bank Credit Card Trxn. Minimum purchase value INR 17490.00",
        "terms": "Valid on Indian Bank cards. Minimum transaction value \u20b917,490. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_44",
        "offerNumber": 44,
        "bank": "Indian Bank",
        "bankIcon": "\ud83c\udfe6",
        "title": "Indian Bank \u20b9250 Off",
        "tag": "INSTANT OFF",
        "tagColor": "#15803d",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 250,
        "maxDiscount": 0,
        "minOrder": 14990,
        "emiType": "Card",
        "description": "Additional Flat INR 250 Instant Discount on Indian Bank Credit Card Trxn. Minimum purchase value INR 14990.00",
        "terms": "Valid on Indian Bank cards. Minimum transaction value \u20b914,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_45",
        "offerNumber": 45,
        "bank": "IDFC FIRST",
        "bankIcon": "\ud83c\udfe2",
        "title": "IDFC FIRST \u20b91000 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#b91c1c",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1000,
        "maxDiscount": 0,
        "minOrder": 49990,
        "emiType": "EMI",
        "description": "Additional INR 1000 Instant Discount on IDFC FIRST Bank 6 month and above EMI Trxn. Minimum purchase value INR 49990.00",
        "terms": "Valid on IDFC FIRST cards. Minimum transaction value \u20b949,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_46",
        "offerNumber": 46,
        "bank": "IDFC FIRST",
        "bankIcon": "\ud83c\udfe2",
        "title": "IDFC FIRST \u20b9750 Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#b91c1c",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 750,
        "maxDiscount": 0,
        "minOrder": 34990,
        "emiType": "EMI",
        "description": "Additional INR 750 Instant Discount on IDFC FIRST Bank 6 month and above EMI Trxn. Minimum purchase value INR 34990.00",
        "terms": "Valid on IDFC FIRST cards. Minimum transaction value \u20b934,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_47",
        "offerNumber": 47,
        "bank": "Yes Bank",
        "bankIcon": "\ud83c\udfe6",
        "title": "Yes Bank 7.5% Off",
        "tag": "EMI SPECIAL",
        "tagColor": "#0369a1",
        "discountType": "percentage",
        "discountPercent": 7.5,
        "discountAmount": 0,
        "maxDiscount": 3000,
        "minOrder": 4990,
        "emiType": "EMI",
        "description": "7.5% Instant Discount up to INR 3000 on Yes Bank Credit Card EMI Trxn. Minimum purchase value INR 4990.00",
        "terms": "Valid on Yes Bank cards. Minimum transaction value \u20b94,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_48",
        "offerNumber": 48,
        "bank": "HSBC",
        "bankIcon": "\ud83d\udc8e",
        "title": "HSBC \u20b91000 Off",
        "tag": "PREMIUM CARD",
        "tagColor": "#b45309",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1000,
        "maxDiscount": 0,
        "minOrder": 49990,
        "emiType": "Non-EMI",
        "description": "Additional flat INR 1000 Instant Discount on HSBC Taj Credit Card on Non-EMI Trxn. Min purchase value INR 49990.00",
        "terms": "Valid on HSBC cards. Minimum transaction value \u20b949,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_49",
        "offerNumber": 49,
        "bank": "HSBC",
        "bankIcon": "\ud83d\udc8e",
        "title": "HSBC \u20b91000 Off",
        "tag": "PREMIUM CARD",
        "tagColor": "#b45309",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1000,
        "maxDiscount": 0,
        "minOrder": 74990,
        "emiType": "Non-EMI",
        "description": "Additional flat INR 1000 Instant Discount on HSBC Taj Credit Card on Non-EMI Trxn. Min purchase value INR 74990.00",
        "terms": "Valid on HSBC cards. Minimum transaction value \u20b974,990. Automatically applied at final checkout."
    },
    {
        "id": "amz_live_offer_50",
        "offerNumber": 50,
        "bank": "HSBC",
        "bankIcon": "\ud83d\udc8e",
        "title": "HSBC 20% Off",
        "tag": "PREMIUM CARD",
        "tagColor": "#b45309",
        "discountType": "percentage",
        "discountPercent": 20.0,
        "discountAmount": 0,
        "maxDiscount": 3000,
        "minOrder": 10000,
        "emiType": "Non-EMI",
        "description": "20% Instant Discount up to INR 3000 on HSBC Taj Credit Card Non-EMI Trxn. Minimum purchase value INR 10000.00",
        "terms": "Valid on HSBC cards. Minimum transaction value \u20b910,000. Automatically applied at final checkout."
    }
],
  croma: [
    {
        "id": "cr_tata_neu",
        "offerNumber": 1,
        "bank": "Tata Neu",
        "bankIcon": "\ud83d\udcb3",
        "title": "Tata Neu HDFC Credit Card",
        "tag": "BEST OFFER",
        "tagColor": "#00b5b5",
        "discountType": "percentage",
        "discountPercent": 5,
        "discountAmount": 0,
        "maxDiscount": 2000,
        "minOrder": 2000,
        "emiType": "Card",
        "description": "5% NeuCoins on Electronics at Croma with Tata Neu Infinity HDFC Card.",
        "terms": "1 NeuCoin = \u20b91. Coins redeemable on future Croma, Air India, Tata CLiQ and BigBasket purchases."
    },
    {
        "id": "cr_icici",
        "offerNumber": 2,
        "bank": "ICICI",
        "bankIcon": "\ud83c\udfe6",
        "title": "ICICI Bank Instant Discount",
        "tag": "INSTANT OFF",
        "tagColor": "#ea580c",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 2000,
        "maxDiscount": 0,
        "minOrder": 20000,
        "emiType": "Card",
        "description": "Flat \u20b92,000 Instant Discount on ICICI Bank Credit Card and EMI.",
        "terms": "Valid on mobile phones priced \u20b920,000 and above at Croma stores and croma.com."
    },
    {
        "id": "cr_federal",
        "offerNumber": 3,
        "bank": "Federal Bank",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "Federal Bank Cards Discount",
        "tag": "CARD OFF",
        "tagColor": "#0284c7",
        "discountType": "percentage",
        "discountPercent": 10,
        "discountAmount": 0,
        "maxDiscount": 1500,
        "minOrder": 10000,
        "emiType": "Non-EMI",
        "description": "10% Instant Discount up to \u20b91,500 on Federal Bank Credit/Debit Cards.",
        "terms": "Valid on Friday & weekend orders. Minimum transaction \u20b910,000."
    },
    {
        "id": "cr_hdfc_emi",
        "offerNumber": 4,
        "bank": "HDFC",
        "bankIcon": "\ud83c\udfdb\ufe0f",
        "title": "HDFC Bank EMI Bonanza",
        "tag": "EMI SPECIAL",
        "tagColor": "#1d4ed8",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1500,
        "maxDiscount": 0,
        "minOrder": 20000,
        "emiType": "EMI",
        "description": "Flat \u20b91,500 Instant Discount on HDFC Bank Credit Card EMI transactions.",
        "terms": "Valid on EMI tenures of 6 months and above."
    },
    {
        "id": "cr_axis",
        "offerNumber": 5,
        "bank": "Axis Bank",
        "bankIcon": "\ud83d\udcb3",
        "title": "Axis Bank Credit Card Off",
        "tag": "INSTANT OFF",
        "tagColor": "#991b1b",
        "discountType": "percentage",
        "discountPercent": 10,
        "discountAmount": 0,
        "maxDiscount": 1500,
        "minOrder": 15000,
        "emiType": "Non-EMI",
        "description": "10% Instant Discount up to \u20b91,500 on Axis Bank Credit Cards.",
        "terms": "Valid across premium smartphones at Croma."
    },
    {
        "id": "cr_sbi",
        "offerNumber": 6,
        "bank": "SBI",
        "bankIcon": "\ud83c\udfe6",
        "title": "SBI Card Instant Discount",
        "tag": "INSTANT OFF",
        "tagColor": "#0284c7",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1250,
        "maxDiscount": 0,
        "minOrder": 15000,
        "emiType": "Non-EMI",
        "description": "Flat \u20b91,250 Off on SBI Credit Card transactions.",
        "terms": "Minimum transaction \u20b915,000 on croma.com."
    },
    {
        "id": "cr_special",
        "offerNumber": 7,
        "bank": "Croma Retail",
        "bankIcon": "\u26a1",
        "title": "Croma Verified Direct Savings",
        "tag": "RETAIL DEAL",
        "tagColor": "#0d9488",
        "discountType": "flat",
        "discountPercent": 0,
        "discountAmount": 1000,
        "maxDiscount": 0,
        "minOrder": 12000,
        "emiType": "Non-EMI",
        "description": "Flat \u20b91,000 Instant Discount on prepaid checkout with all Bank Cards.",
        "terms": "Direct discount auto-applied at checkout for verified Croma customers."
    }
],
};

/**
 * Format price number as Indian Rupee string
 */
export function formatINR(val) {
  if (typeof val !== "number" || isNaN(val)) return "₹0";
  return `₹${Math.round(val).toLocaleString("en-IN")}`;
}

/**
 * Normalizes channel/store name to a unified API store key
 */
export function normalizeChannelKey(channel) {
  const c = String(channel || "").toLowerCase();
  if (c.includes("jio")) return "jiomart";
  if (c.includes("reliance")) return "reliance";
  if (c.includes("flipkart")) return "flipkart";
  if (c.includes("amazon")) return "amazon";
  if (c.includes("croma")) return "croma";
  if (c.includes("samsung")) return "samsung";
  if (c.includes("apple")) return "apple";
  if (c.includes("vivo")) return "vivo";
  if (c.includes("oppo")) return "oppo";
  if (c.includes("xiaomi") || c.includes("mi store")) return "xiaomi";
  return "jiomart";
}

/**
 * Calculate applicable discount amount for a specific offer and price
 */
export function calculateDiscount(offer, priceNum) {
  if (!priceNum || priceNum < (offer.minOrder || 0)) return 0;

  if (offer.discountType === "percentage") {
    const rawDisc = (priceNum * (offer.discountPercent || 0)) / 100;
    return offer.maxDiscount ? Math.min(rawDisc, offer.maxDiscount) : rawDisc;
  }
  if (offer.discountType === "flat") {
    return offer.discountAmount || 0;
  }
  return 0;
}

/**
 * Returns all bank offers for a given product with computed discount and effective price
 */
// The PLATFORM_BANK_OFFERS list above is typed into the code, not read from the stores, so it is
// switched off: no offer, saving or "effective price" is shown from it. Real offers are read from
// each product's own page by the backend (/api/product-details) and shown in LiveProductDetails.
export const USE_SAVED_OFFER_LIST = false;

export function getProductOffers(product) {
  if (!product || !USE_SAVED_OFFER_LIST) return [];

  const priceNum =
    typeof product.priceNum === "number" && product.priceNum > 0
      ? product.priceNum
      : parsePriceNumber(product.price);

  const channelKey = normalizeChannelKey(product.channel || product.badgeType || product.seller);
  const baseOffers = PLATFORM_BANK_OFFERS[channelKey] || PLATFORM_BANK_OFFERS.amazon;

  return baseOffers.map((offer) => {
    const disc = calculateDiscount(offer, priceNum);
    const eff = Math.max(0, priceNum - disc);
    const isEligible = priceNum >= (offer.minOrder || 0);

    return {
      ...offer,
      calculatedDiscount: Math.round(disc),
      discountFormatted: disc > 0 ? formatINR(disc) : (offer.discountPercent ? `${offer.discountPercent}% OFF` : formatINR(offer.discountAmount)),
      effectivePrice: Math.round(eff),
      effectivePriceFormatted: formatINR(eff),
      isEligible: isEligible,
      minRequiredDiff: isEligible ? 0 : Math.max(0, (offer.minOrder || 0) - priceNum),
    };
  });
}

/**
 * Returns the best (highest discount) bank offer for a product
 */
export function getBestBankOffer(product) {
  const offers = getProductOffers(product);
  if (!offers || offers.length === 0) return null;

  const eligible = offers.filter((o) => o.isEligible && o.calculatedDiscount > 0);
  if (eligible.length > 0) {
    return eligible.reduce((best, curr) =>
      curr.calculatedDiscount > best.calculatedDiscount ? curr : best
    );
  }

  // If none eligible by threshold, find the lowest minOrder offer
  return offers[0];
}

/**
 * Extract clean canonical smartphone model name for cross-platform comparison
 */
// Words that turn one phone into a different model ("T4" vs "T4 Lite", "15" vs "15 Pro").
const VARIANT_WORDS = new Set([
  "pro", "max", "promax", "ultra", "plus", "lite", "mini", "neo", "fe", "prime",
  "edge", "fold", "flip", "power", "turbo", "x", "r", "s", "e", "a", "t", "+",
]);

/**
 * True when two canonical model strings describe the same phone model.
 * One may contain the other (titles carry colours etc.), but the extra words must not be a
 * variant word, so "vivo t4" does not match "vivo t4 lite".
 */
export function isSameModel(a = "", b = "") {
  if (!a || !b) return false;
  const [shorter, longer] = a.length <= b.length ? [a, b] : [b, a];
  if (!longer.includes(shorter)) return false;
  const shortTokens = new Set(shorter.split(" "));
  const extra = longer.split(" ").filter((t) => t && !shortTokens.has(t));
  return !extra.some((t) => VARIANT_WORDS.has(t));
}

/**
 * Storage size in GB from a listing title ("4GB RAM, 64GB" -> 64, "(Gold, 128 GB)" -> 128, "1TB" -> 1024).
 * Storage is the largest size mentioned; values under 32 GB are treated as RAM, so returns null if unsure.
 */
export function extractStorageGB(title = "") {
  const sizes = [...String(title).matchAll(/(\d+(?:\.\d+)?)\s*(gb|tb)\b/gi)].map(
    (m) => parseFloat(m[1]) * (m[2].toLowerCase() === "tb" ? 1024 : 1)
  );
  const largest = sizes.length ? Math.max(...sizes) : 0;
  return largest >= 32 ? largest : null;
}

export function extractCanonicalPhoneModel(title = "") {
  if (!title) return "";
  let clean = title
    .replace(/\(.*?\)/g, "") // remove (Blue, 128 GB)
    .replace(/\[.*?\]/g, "")
    .replace(/\b(5g|4g|lte)\b/gi, "")
    .replace(/\b\d+\s*(gb|tb|mb)\b/gi, "")
    .replace(/\b(ram|rom|storage)\b/gi, "")
    .replace(/[,;]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase(); // stores differ in case ("vivo" vs "Vivo"); compare case-insensitively
  return clean;
}

/**
 * Get Cross-Platform Price Comparison across all supported stores
 * Matches product in catalog or computes authentic benchmark pricing
 */
const REFURB_RE = /\b(re-?newed|refurbished|renewed|pre-?owned|certified re)/i;

export function getCrossPlatformComparison(product, allUnifiedProducts = []) {
  if (!product) return [];

  const targetModel = extractCanonicalPhoneModel(product.name || product.title || "");
  const targetStorage = extractStorageGB(product.name || product.title || "");

  const STORES = [
    {
      id: "jiomart",
      name: "JioMart",
      badge: "JioMart Verified",
      color: "#0078ad",
      icon: "🔵",
      homeUrl: "https://www.jiomart.com",
    },
    {
      id: "reliance",
      name: "Reliance Digital",
      badge: "Reliance Assured",
      color: "#e42529",
      icon: "🔴",
      homeUrl: "https://www.reliancedigital.in",
    },
    {
      id: "flipkart",
      name: "Flipkart",
      badge: "Flipkart Assured",
      color: "#2874F0",
      icon: "🛍️",
      homeUrl: "https://www.flipkart.com",
    },
    {
      id: "amazon",
      name: "Amazon",
      badge: "Amazon Prime",
      color: "#FF9900",
      icon: "🟠",
      homeUrl: "https://www.amazon.in",
    },
    {
      id: "croma",
      name: "Croma",
      badge: "Croma Verified",
      color: "#00b5b5",
      icon: "🟢",
      homeUrl: "https://www.croma.com",
    },
    {
      id: "samsung",
      name: "Samsung",
      badge: "Samsung Official",
      color: "#1428a0",
      icon: "📱",
      homeUrl: "https://www.samsung.com/in/",
    },
    {
      id: "apple",
      name: "Apple",
      badge: "Apple Official",
      color: "#555555",
      icon: "🍎",
      homeUrl: "https://www.apple.com/in/",
    },
    {
      id: "vivo",
      name: "Vivo",
      badge: "Vivo Official",
      color: "#415fff",
      icon: "📱",
      homeUrl: "https://www.vivo.com/in/",
    },
    {
      id: "oppo",
      name: "Oppo",
      badge: "Oppo Official",
      color: "#008b47",
      icon: "📱",
      homeUrl: "https://www.oppo.com/in/",
    },
    {
      id: "xiaomi",
      name: "Xiaomi Mi",
      badge: "Mi Store",
      color: "#ff6700",
      icon: "📱",
      homeUrl: "https://www.mi.com/in/",
    },
  ];

  const currentChannel = normalizeChannelKey(product.channel || product.badgeType || product.seller);

  const priceOf = (p) =>
    typeof p.priceNum === "number" && p.priceNum > 0 ? p.priceNum : parsePriceNumber(p.price);

  const comparisons = STORES.filter((store) => !HIDDEN_STORES.has(store.id)).map((store) => {
    const isCurrentStore = store.id === currentChannel;

    // Only real scraped listings are compared. If a store has no matching listing we say so
    // instead of estimating a price.
    let matchedItem = null;
    if (!isCurrentStore && allUnifiedProducts && allUnifiedProducts.length > 0) {
      const matches = allUnifiedProducts.filter((p) => {
        const pChan = normalizeChannelKey(p.channel || p.badgeType || p.seller);
        if (pChan !== store.id) return false;
        if (p.matchType === "related") return false; // not the searched product
        const pModel = extractCanonicalPhoneModel(p.name || p.title || "");
        if (!isSameModel(targetModel, pModel)) return false;
        // New vs refurbished ("Certified Re-Newed" on the Samsung store) are different products.
        if (REFURB_RE.test(p.name || p.title || "") !== REFURB_RE.test(product.name || product.title || "")) return false;
        // Like-for-like only: a 128 GB listing is not "the same phone" as the 64 GB one being viewed.
        const pStorage = extractStorageGB(p.name || p.title || "");
        return !(targetStorage && pStorage && pStorage !== targetStorage);
      });
      // Prefer in-stock listings, then the cheapest real price.
      matchedItem = matches
        .filter((p) => priceOf(p) > 0)
        .sort((a, b) => (a.inStock === false) - (b.inStock === false) || priceOf(a) - priceOf(b))[0] || null;
    }

    const queryEnc = encodeURIComponent(product.name || targetModel || "mobile");
    const searchUrls = {
      jiomart: `https://www.jiomart.com/search/${queryEnc}`,
      reliance: `https://www.reliancedigital.in/search?q=${queryEnc}`,
      flipkart: `https://www.flipkart.com/search?q=${queryEnc}`,
      amazon: `https://www.amazon.in/s?k=${queryEnc}`,
      croma: `https://www.croma.com/searchB?q=${queryEnc}`,
    };
    const searchUrl = searchUrls[store.id] || store.homeUrl;

    const source = isCurrentStore ? product : matchedItem;
    const available = Boolean(source) && priceOf(source) > 0;

    if (!available) {
      return {
        storeId: store.id,
        storeName: store.name,
        badge: store.badge,
        color: store.color,
        icon: store.icon,
        storeIcon: store.icon,
        isCurrentStore,
        available: false,
        matchedTitle: "",
        listedPrice: "Not found",
        listedPriceFormatted: "Not found",
        listedPriceNum: null,
        bestBankOfferTitle: "—",
        bestBankSavings: 0,
        bestBankSavingsFormatted: "—",
        bankDiscountFormatted: "—",
        effectivePrice: null,
        effectivePriceFormatted: "—",
        url: searchUrl,
        productUrl: searchUrl,
        inStock: false,
        deliveryTime: "",
      };
    }

    const listedPriceNum = priceOf(source);
    const url = source.url || source.directUrl || searchUrl;
    const storeBestOffer = getBestBankOffer({
      price: formatINR(listedPriceNum),
      priceNum: listedPriceNum,
      channel: store.id,
      name: product.name,
    });
    const storeBankSavings =
      storeBestOffer && storeBestOffer.isEligible ? storeBestOffer.calculatedDiscount : 0;
    const storeEffectivePrice = Math.max(0, listedPriceNum - storeBankSavings);

    return {
      storeId: store.id,
      storeName: store.name,
      badge: store.badge,
      color: store.color,
      icon: store.icon,
      storeIcon: store.icon,
      isCurrentStore,
      available: true,
      matchedTitle: source.name || source.title || "",
      listedPrice: formatINR(listedPriceNum),
      listedPriceFormatted: formatINR(listedPriceNum),
      listedPriceNum,
      bestBankOfferTitle: storeBankSavings > 0 ? storeBestOffer.title : "No eligible bank offer",
      bestBankSavings: storeBankSavings,
      bestBankSavingsFormatted: formatINR(storeBankSavings),
      bankDiscountFormatted: storeBankSavings > 0 ? `-${formatINR(storeBankSavings)}` : "—",
      effectivePrice: storeEffectivePrice,
      effectivePriceFormatted: formatINR(storeEffectivePrice),
      url,
      productUrl: url,
      sourceProduct: { ...source, channel: source.channel || store.id, store: source.store || store.id },
      inStock: source.inStock !== false,
      deliveryTime: "",
    };
  });

  let minEffPrice = Infinity;
  comparisons.forEach((c) => {
    if (c.available && c.effectivePrice > 0 && c.effectivePrice < minEffPrice) {
      minEffPrice = c.effectivePrice;
    }
  });

  return comparisons.map((c) => ({
    ...c,
    isLowest: c.available && c.effectivePrice === minEffPrice,
  }));
}
