from __future__ import annotations

import csv
import os
from pathlib import Path
import re
import hashlib
import hmac
import secrets
import tkinter as tk
from datetime import date, datetime
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont
from typing import Any

import database
import logic

# Direct paths to the image files
CAMPUS_BG_PATH = Path(__file__).resolve().with_name("college.webp")   # Campus background photo
COLLEGE_LOGO_PATH = Path(__file__).resolve().with_name("logo.png")   # Faculty logo

try:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageTk
except ImportError:
    Image = ImageDraw = ImageEnhance = ImageFilter = ImageTk = None

# External visual assets are loaded from college.jpg and logo.png using the direct paths above.
def prepare_logo(image_path: Path) -> "Image.Image":
    """Crop the faculty logo and remove only the white background connected to its edges."""
    if Image is None or ImageDraw is None:
        raise RuntimeError("Pillow is required to prepare the transparent faculty logo.")

    logo = Image.open(image_path).convert("RGBA")

    # If the logo already has real transparency, keep it as-is and only crop the empty margins.
    if logo.getchannel("A").getextrema()[0] < 255:
        bbox = logo.getbbox()
        return logo.crop(bbox) if bbox else logo

    # Work on an RGB copy and flood-fill near-white pixels connected to the image edge.
    # This preserves white details enclosed inside the emblem as much as possible.
    rgb = logo.convert("RGB")
    marker_color = (255, 0, 255)
    ImageDraw.floodfill(rgb, (0, 0), marker_color, thresh=42)
    rgb_pixels = rgb.load()
    rgba_pixels = logo.load()
    for y in range(logo.height):
        for x in range(logo.width):
            if rgb_pixels[x, y] == marker_color:
                rgba_pixels[x, y] = (255, 255, 255, 0)

    bbox = logo.getbbox()
    if bbox:
        logo = logo.crop(bbox)
    return logo


# ---- Color Palette & Theme Tokens -----------------------------------------
BG = "#F1F5F9"
PANEL = "#FFFFFF"
SOFT_PANEL = "#F8FAFC"
INK = "#0F172A"
MUTED = "#475569"
LINE = "#CBD5E1"
NAVY = "#0F2942"
NAVY_HOVER = "#1A3F63"
TEAL = "#0D9488"
TEAL_DARK = "#0F766E"
TEAL_PALE = "#CCFBF1"
AMBER = "#B45309"
AMBER_PALE = "#FEF3C7"
RED = "#B91C1C"
RED_PALE = "#FEE2E2"

LOGIN_BG = "#0B1E33"
LOGIN_CARD = "#102A43"
LOGIN_FIELD_BG = "#1B3B5A"
LOGIN_BORDER = "#2B537A"
ACCENT = "#D95D24"
ACCENT_HOVER = "#B84918"

RELEASED_LABEL = "Released / Active"
LOCKED_LABEL = "Upcoming / Not Yet Released"

# ---- Demo Authentication & Pre-Approved Student Roster ---------------------
ADMIN_USERNAME = os.environ.get("REVIEWS_ADMIN_USERNAME", "admin123")
ADMIN_PASSWORD = os.environ.get("REVIEWS_ADMIN_PASSWORD", "1238")
ROSTER_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "students_roster.csv")
NATIONAL_ID_PATTERN = r"30[0-9]{12}"

# When REQUIRE_PREAPPROVED_ROSTER is True, a student can only create an account
# or sign in if their National ID is in APPROVED_STUDENT_IDS (simulating Student
# Affairs / Admin pre-verification). Set to False if open format-valid sign-up is desired.
REQUIRE_PREAPPROVED_ROSTER = True

def load_approved_roster() -> dict[str, str]:
    """Load the official roster maintained by Student Affairs.

    CSV columns: national_id,email. No sample/student personal data is shipped.
    """
    roster: dict[str, str] = {}
    if not os.path.isfile(ROSTER_FILE):
        return roster
    try:
        with open(ROSTER_FILE, "r", encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                national_id = (row.get("national_id") or "").strip()
                email = (row.get("email") or "").strip().lower()
                if re.fullmatch(NATIONAL_ID_PATTERN, national_id) and "@" in email:
                    roster[national_id] = email
    except (OSError, csv.Error):
        return {}
    return roster


APPROVED_STUDENT_IDS: dict[str, str] = load_approved_roster()
DEFAULT_STUDENT_ACCOUNTS: dict[str, dict[str, str]] = {}

DEFAULT_SERVICES = [
    {"name": "Library", "time_gated": False, "released": True},
    {"name": "Wi-Fi", "time_gated": False, "released": True},
    {"name": "Laboratories", "time_gated": False, "released": True},
    {"name": "Classrooms", "time_gated": False, "released": True},
    {"name": "Student Affairs", "time_gated": False, "released": True},
    {"name": "Course Books & Materials", "time_gated": True, "released": True},
    {"name": "Quizzes", "time_gated": True, "released": False},
    {"name": "Assignments", "time_gated": True, "released": False},
    {"name": "Midterm Exams", "time_gated": True, "released": False},
]

DEFAULT_REVIEWS = [
    {
        "service": "Library",
        "rating": 4,
        "sentiment": "Positive",
        "method": "Model (mock)",
        "comment": "Quiet study areas are useful; a few more evening seats would help.",
        "created": "2026-11-28",
    },
    {
        "service": "Library",
        "rating": 3,
        "sentiment": "Neutral",
        "method": "Rule-Based Fallback",
        "comment": "Study space is comfortable, but opening hours feel limited.",
        "created": "2026-11-25",
    },
    {
        "service": "Wi-Fi",
        "rating": 2,
        "sentiment": "Negative",
        "method": "Model (mock)",
        "comment": "Connection drops in busy study areas and coverage is inconsistent.",
        "created": "2026-11-27",
    },
    {
        "service": "Wi-Fi",
        "rating": 3,
        "sentiment": "Neutral",
        "method": "Rule-Based Fallback",
        "comment": "Wi-Fi is fast near the entrance, slower in lecture rooms.",
        "created": "2026-11-23",
    },
    {
        "service": "Laboratories",
        "rating": 2,
        "sentiment": "Negative",
        "method": "Model (mock)",
        "comment": "Some lab computers are slow and equipment needs maintenance.",
        "created": "2026-11-26",
    },
    {
        "service": "Laboratories",
        "rating": 4,
        "sentiment": "Positive",
        "method": "Model (mock)",
        "comment": "Helpful lab sessions, although a few computers are unavailable.",
        "created": "2026-11-20",
    },
    {
        "service": "Classrooms",
        "rating": 3,
        "sentiment": "Neutral",
        "method": "Rule-Based Fallback",
        "comment": "Projectors work well, but classroom seating could be improved.",
        "created": "2026-11-22",
    },
    {
        "service": "Student Affairs",
        "rating": 4,
        "sentiment": "Positive",
        "method": "Model (mock)",
        "comment": "The office is helpful; response times can vary at busy times.",
        "created": "2026-11-19",
    },
    {
        "service": "Course Books & Materials",
        "rating": 4,
        "sentiment": "Positive",
        "method": "Model (mock)",
        "comment": "Course materials are easy to find and well organized.",
        "created": "2026-11-24",
    },
    {
        "service": "Quizzes",
        "rating": 3,
        "sentiment": "Neutral",
        "method": "Rule-Based Fallback",
        "comment": "Quiz instructions are clear, but the available time feels short.",
        "created": "2026-11-21",
    },
]

ISSUE_GUIDANCE = [
    (
        "Connection & coverage",
        ("connection", "coverage", "wi-fi", "wifi", "slow"),
        "Review access-point coverage and peak-hour capacity.",
    ),
    (
        "Equipment & availability",
        ("computer", "equipment", "maintenance", "unavailable"),
        "Prioritize equipment checks and publish availability updates.",
    ),
    (
        "Access & opening hours",
        ("hours", "opening", "evening", "seat", "study space"),
        "Review high-demand hours and communicate capacity options.",
    ),
    (
        "Instructions & feedback",
        ("instructions", "feedback", "available time", "short"),
        "Clarify assessment instructions and set feedback expectations.",
    ),
    (
        "Response time",
        ("response", "wait", "busy times"),
        "Share expected response windows and review peak-time staffing.",
    ),
]

TRANSLATIONS = {
    "EN": {
        "Reviews Analyzer": "Reviews Analyzer",
        "Campus Reviews Analyzer": "Campus Reviews Analyzer",
        "Privacy-first insight for better learning": "Privacy-first insight for better learning",
        "Welcome": "Welcome back 👋",
        "Choose a role and authenticate to explore Reviews Analyzer.": "Choose a role and authenticate to explore Reviews Analyzer.",
        "Continue as": "Continue as",
        "Admin / Staff": "Admin / Staff",
        "Student": "Student",
        "Username": "Username",
        "Password": "Password",
        "Confirm Password": "Confirm Password",
        "New Password": "New Password",
        "National ID": "National ID",
        "University / Contact Email": "University / Contact Email",
        "Sign In": "Sign In",
        "Create Password": "Create Password",
        "Save Password": "Save Password",
        "Forgot Password": "Forgot Password",
        "Admin / Staff sign-in": "Admin / Staff sign-in",
        "Student account sign-in": "Student account sign-in",
        "Create student password": "Create student password",
        "Reset forgotten password": "Reset forgotten password",
        "Sign in with your verified student account. Your National ID is never linked to submitted reviews.": "Sign in with your verified student account. Your National ID is never linked to submitted reviews.",
        "Set a password for your student account. Once created, you can sign in anytime using your National ID and password.": "Set a password for your student account. Once created, you can sign in anytime using your National ID and password.",
        "Enter your National ID and registered email to receive a reset token/link and set a new password.": "Enter your National ID and registered email to receive a reset token/link and set a new password.",
        "Send Reset Link": "Send Reset Link",
        "Reset Link Sent": "Reset Link Sent",
        "A password reset link/token has been prepared for {email}. Enter your new password below to complete reset.": "A password reset link/token has been prepared for {email}. Enter your new password below to complete reset.",
        "Update Password": "Update Password",
        "Password Updated": "Password Updated",
        "Your password has been updated. You can now sign in with your new password.": "Your password has been updated. You can now sign in with your new password.",
        "Account Created": "Account Created",
        "Your student password has been saved for this demo session. You can sign in now.": "Your student password has been saved for this demo session. You can sign in now.",
        "Not on approved roster": "Not on approved roster",
        "This National ID is not in the pre-approved faculty roster. Please contact Student Affairs or switch roster verification.": "This National ID is not in the pre-approved faculty roster. Please contact Student Affairs or switch roster verification.",
        "Account already exists": "Account already exists",
        "A password is already set for this National ID. Use Sign In or Forgot Password.": "A password is already set for this National ID. Use Sign In or Forgot Password.",
        "Account not found": "Account not found",
        "No student account found for this National ID yet. Create a password first.": "No student account found for this National ID yet. Create a password first.",
        "Email mismatch": "Email mismatch",
        "Enter the email address registered with this National ID.": "Enter the email address registered with this National ID.",
        "Invalid email": "Invalid email",
        "Enter a valid email address.": "Enter a valid email address.",
        "Weak password": "Weak password",
        "Password must be at least 6 characters long.": "Password must be at least 6 characters long.",
        "Password mismatch": "Password mismatch",
        "Password and confirmation do not match.": "Password and confirmation do not match.",
        "Pre-approved roster active": "Pre-approved faculty roster active (e.g. 30501011234567 / Password123)",
        "Open format mode active": "Open 14-digit (30...) student sign-up mode active",
        "Do not include names, email addresses, or identifying details in feedback.": "Do not include names, email addresses, or identifying details in feedback.",
        "EN / عربي": "EN / عربي",
        "Period ended": "Period ended",
        "AVAILABILITY PERIOD": "AVAILABILITY PERIOD",
        "No date limit": "No date limit",
        "Active from (YYYY-MM-DD)": "Active from (YYYY-MM-DD)",
        "Active through (YYYY-MM-DD)": "Active through (YYYY-MM-DD)",
        "Invalid availability period": "Invalid availability period",
        "Enter both dates or leave both blank.": "Enter both dates or leave both blank.",
        "Use YYYY-MM-DD for both dates.": "Use YYYY-MM-DD for both dates.",
        "The start date must be on or before the end date.": "The start date must be on or before the end date.",
        "Opens on {date}; ratings are unavailable until then.": "Opens on {date}; ratings are unavailable until then.",
        "The rating period ended on {date}.": "The rating period ended on {date}.",
        "Admin / Staff only": "Admin / Staff only",
        "Only Admin / Staff can view reports and export summaries.": "Only Admin / Staff can view reports and export summaries.",
        "Demo data only": "Demo data only",
        "CSV files": "CSV files",
        "Incorrect sign-in": "Incorrect sign-in",
        "Invalid username or password.": "Invalid username or password.",
        "Invalid National ID": "Invalid National ID",
        "Enter a valid 14-digit National ID starting with 30.": "Enter a valid 14-digit National ID starting with 30.",
        "CAMPUS INSIGHTS": "CAMPUS INSIGHTS",
        "Dashboard & Reports": "Dashboard & Reports",
        "Reviews & Analysis": "Reviews & Analysis",
        "Services & Release Controls": "Services & Release Controls",
        "Local demo · No live database": "Local demo · No live database",
        "Go Back": "Logout",
        "Demo workspace": "Demo workspace",
        "Dashboard": "Dashboard",
        "Reviews": "Reviews",
        "Add Review": "Add Review",
        "Services": "Services",
        "TOTAL REVIEWS": "TOTAL REVIEWS",
        "Anonymized feedback": "Anonymized feedback",
        "AVERAGE RATING": "AVERAGE RATING",
        "Across all services": "Across all services",
        "POSITIVE SENTIMENT": "POSITIVE SENTIMENT",
        "SERVICES": "SERVICES",
        "Campus & learning platform": "Campus & learning platform",
        "positive": "positive",
        "negative": "negative",
        "Service satisfaction": "Service satisfaction",
        "Average rating from 1 to 5 · live from demo reviews": "Average rating from 1 to 5 · live from demo reviews",
        "Sentiment breakdown": "Sentiment breakdown",
        "Hybrid labels · model / fallback": "Hybrid labels · model / fallback",
        "reviews": "reviews",
        "Recurring issues & improvement ideas": "Recurring issues & improvement ideas",
        "Predefined themes matched against anonymized review text.": "Predefined themes matched against anonymized review text.",
        "Export Summary": "Export Summary",
        "RECURRING ISSUE": "RECURRING ISSUE",
        "MENTIONS": "MENTIONS",
        "PREDEFINED IMPROVEMENT SUGGESTION": "PREDEFINED IMPROVEMENT SUGGESTION",
        "Connection & coverage": "Connection & coverage",
        "Review access-point coverage and peak-hour capacity.": "Review access-point coverage and peak-hour capacity.",
        "Equipment & availability": "Equipment & availability",
        "Prioritize equipment checks and publish availability updates.": "Prioritize equipment checks and publish availability updates.",
        "Access & opening hours": "Access & opening hours",
        "Review high-demand hours and communicate capacity options.": "Review high-demand hours and communicate capacity options.",
        "Instructions & feedback": "Instructions & feedback",
        "Clarify assessment instructions and set feedback expectations.": "Clarify assessment instructions and set feedback expectations.",
        "Response time": "Response time",
        "Share expected response windows and review peak-time staffing.": "Share expected response windows and review peak-time staffing.",
        "DATE": "DATE",
        "SERVICE": "SERVICE",
        "RATING": "RATING",
        "SENTIMENT": "SENTIMENT",
        "ANALYSIS METHOD": "ANALYSIS METHOD",
        "RELEASE STATUS": "RELEASE STATUS",
        "ANONYMIZED REVIEW": "ANONYMIZED REVIEW",
        "Search": "Search",
        "All services": "All services",
        "All sentiments": "All sentiments",
        "Release status": "Release status",
        "All release statuses": "All release statuses",
        "Role: {role} · No student identifiers are stored.": "Role: {role} · No student identifiers are stored.",
        "Delete Selected Review": "Delete Selected Review",
        "Select a review": "Select a review",
        "Choose a review row to delete.": "Choose a review row to delete.",
        "Delete review": "Delete review",
        "Delete the selected review for {service}? This cannot be undone.": "Delete the selected review for {service}? This cannot be undone.",
        "Share anonymous feedback": "Share anonymous feedback",
        "Help campus and teaching teams identify practical improvements. No student name or email is collected.": "Help campus and teaching teams identify practical improvements. No student name or email is collected.",
        "Campus service or learning item": "Campus service or learning item",
        "Availability: {status}": "Availability: {status}",
        "No services are configured": "No services are configured",
        "An administrator can add services before feedback is submitted.": "An administrator can add services before feedback is submitted.",
        "You can submit a rating for this service or learning item.": "You can submit a rating for this service or learning item.",
        "This item cannot be rated before the faculty releases it. Please check again after it becomes active.": "This item cannot be rated before the faculty releases it. Please check again after it becomes active.",
        "Your rating": "Your rating",
        "Feedback (optional)": "Feedback (optional)",
        "Please avoid names, email addresses, or details that identify a person.": "Please avoid names, email addresses, or details that identify a person.",
        "Submit Anonymous Review": "Submit Anonymous Review",
        "Service unavailable": "Service unavailable",
        "Select an available service.": "Select an available service.",
        "Item not released": "Item not released",
        "Invalid rating": "Invalid rating",
        "Choose a rating from 1 to 5.": "Choose a rating from 1 to 5.",
        "Review submitted": "Review submitted",
        "Your anonymous review has been added.": "Your anonymous review has been added.",
        "Privacy & analysis": "Privacy & analysis",
        "Reviews are stored in memory only for this demo. Sentiment is labeled Positive, Neutral, or Negative with an analysis-method label; no personal identifiers are requested.": "Reviews are stored in memory only for this demo. Sentiment is labeled Positive, Neutral, or Negative with an analysis-method label; no personal identifiers are requested.",
        "Manage campus and learning services": "Manage campus and learning services",
        "Release controls apply to time-sensitive learning items. Locked items cannot receive new ratings.": "Release controls apply to time-sensitive learning items. Locked items cannot receive new ratings.",
        "SERVICE / LEARNING ITEM": "SERVICE / LEARNING ITEM",
        "AVAILABILITY": "AVAILABILITY",
        "ADMIN ACTION": "ADMIN ACTION",
        "Release-gated": "Release-gated",
        "Standard service": "Standard service",
        "Set to Locked": "Set to Locked",
        "Set to Released": "Set to Released",
        "Always open": "Always open",
        "Select a service": "Select a service",
        "Choose a service row to remove.": "Choose a service row to remove.",
        "Choose a release-gated item first.": "Choose a release-gated item first.",
        "Not release-gated": "Not release-gated",
        "This service is always open and does not have a release control.": "This service is always open and does not have a release control.",
        "Toggle Selected Release": "Toggle Selected Release",
        "Status changes take effect immediately in review forms and filters.": "Status changes take effect immediately in review forms and filters.",
        "Add a service or learning item": "Add a service or learning item",
        "Name": "Name",
        "Release-gated learning item": "Release-gated learning item",
        "Released / Active": "Released / Active",
        "Name required": "Name required",
        "Enter a service or learning item name.": "Enter a service or learning item name.",
        "Already exists": "Already exists",
        "That service is already in the list.": "That service is already in the list.",
        "Add Service": "Add Service",
        "Remove Selected Service": "Remove Selected Service",
        "Removing a service also removes its associated demo reviews. Service availability is visible to all roles.": "Removing a service also removes its associated demo reviews. Service availability is visible to all roles.",
        "Remove service": "Remove service",
        "Remove {service} and its associated demo reviews?": "Remove {service} and its associated demo reviews?",
        "Export anonymized Reviews Analyzer summary": "Export anonymized Reviews Analyzer summary",
        "reviews_analyzer_summary.csv": "reviews_analyzer_summary.csv",
        "Export failed": "Export failed",
        "Could not write the CSV file:\n{error}": "Could not write the CSV file:\n{error}",
        "Export complete": "Export complete",
        "Anonymized summary exported as CSV.": "Anonymized summary exported as CSV.",
        "Positive": "Positive",
        "Neutral": "Neutral",
        "Negative": "Negative",
        "Model (mock)": "Model (mock)",
        "Rule-Based Fallback": "Rule-Based Fallback",
        "Upcoming / Not Yet Released": "Upcoming / Not Yet Released",
        "Library": "Library",
        "Wi-Fi": "Wi-Fi",
        "Laboratories": "Laboratories",
        "Classrooms": "Classrooms",
        "Student Affairs": "Student Affairs",
        "Course Books & Materials": "Course Books & Materials",
        "Quizzes": "Quizzes",
        "Assignments": "Assignments",
        "Midterm Exams": "Midterm Exams",
        "Available to Rate": "Available to Rate",
        "Choose an item below and tap Rate to share your anonymous feedback.": "Choose an item below and tap Rate to share your anonymous feedback.",
        "Rate": "Rate",
        "Not available yet": "Not available yet",
        "Back to list": "Back to list",
    },
    "AR": {
        "Reviews Analyzer": "محلل التقييمات",
        "Campus Reviews Analyzer": "محلل تقييمات الحرم الجامعي",
        "Privacy-first insight for better learning": "رؤى تحترم الخصوصية لتحسين تجربة التعلم",
        "Welcome": "أهلاً بك 👋",
        "Choose a role and authenticate to explore Reviews Analyzer.": "اختر الدور وأكمل التحقق للدخول إلى محلل التقييمات.",
        "Continue as": "المتابعة بصفة",
        "Admin / Staff": "مسؤول / موظف",
        "Student": "طالب",
        "Username": "اسم المستخدم",
        "Password": "كلمة المرور",
        "Confirm Password": "تأكيد كلمة المرور",
        "New Password": "كلمة المرور الجديدة",
        "National ID": "الرقم القومي",
        "University / Contact Email": "البريد الإلكتروني الجامعي / المسجل",
        "Sign In": "تسجيل الدخول",
        "Create Password": "إنشاء كلمة مرور",
        "Save Password": "حفظ كلمة المرور",
        "Forgot Password": "نسيت كلمة المرور",
        "Admin / Staff sign-in": "دخول المسؤول / الموظف",
        "Student account sign-in": "دخول حساب الطالب",
        "Create student password": "إنشاء كلمة مرور للطالب",
        "Reset forgotten password": "إعادة تعيين كلمة المرور",
        "Sign in with your verified student account. Your National ID is never linked to submitted reviews.": "سجّل الدخول بحسابك الطلابي؛ لا يتم ربط الرقم القومي بأي تقييم يتم إرساله.",
        "Set a password for your student account. Once created, you can sign in anytime using your National ID and password.": "أنشئ كلمة مرور لحسابك، وبعد حفظها يمكنك الدخول في أي وقت بالرقم القومي وكلمة المرور.",
        "Enter your National ID and registered email to receive a reset token/link and set a new password.": "أدخل الرقم القومي والبريد الإلكتروني لإرسال رابط إعادة التعيين وتحديد كلمة مرور جديدة.",
        "Send Reset Link": "إرسال رابط الاستعادة",
        "Reset Link Sent": "تم تجهيز رابط الاستعادة",
        "A password reset link/token has been prepared for {email}. Enter your new password below to complete reset.": "تم تجهيز رابط استعادة كلمة المرور للبريد {email}. أدخل كلمة المرور الجديدة بالأسفل لإتمام التعيين.",
        "Update Password": "تحديث كلمة المرور",
        "Password Updated": "تم تحديث كلمة المرور",
        "Your password has been updated. You can now sign in with your new password.": "تم تحديث كلمة المرور بنجاح. يمكنك الآن تسجيل الدخول بكلمة المرور الجديدة.",
        "Account Created": "تم إنشاء الحساب",
        "Your student password has been saved for this demo session. You can sign in now.": "تم حفظ كلمة مرور الطالب في هذه الجلسة التجريبية، ويمكنك تسجيل الدخول الآن.",
        "Not on approved roster": "غير مدرج في كشف الطلاب المعتمد",
        "This National ID is not in the pre-approved faculty roster. Please contact Student Affairs or switch roster verification.": "هذا الرقم القومي غير موجود في الكشف المعتمد مسبقاً. راجع شؤون الطلاب أو غيّر وضع التحقق من الكشف.",
        "Account already exists": "الحساب مسجل بالفعل",
        "A password is already set for this National ID. Use Sign In or Forgot Password.": "توجد كلمة مرور مسجلة لهذا الرقم القومي بالفعل. استخدم تسجيل الدخول أو نسيت كلمة المرور.",
        "Account not found": "الحساب غير موجود",
        "No student account found for this National ID yet. Create a password first.": "لا يوجد حساب مسجل لهذا الرقم القومي بعد. أنشئ كلمة مرور أولاً.",
        "Email mismatch": "البريد الإلكتروني غير مطابق",
        "Enter the email address registered with this National ID.": "أدخل البريد الإلكتروني المسجل لهذا الرقم القومي.",
        "Invalid email": "بريد إلكتروني غير صالح",
        "Enter a valid email address.": "أدخل بريداً إلكترونياً صحيحاً.",
        "Weak password": "كلمة مرور قصيرة",
        "Password must be at least 6 characters long.": "يجب أن تتكون كلمة المرور من 6 أحرف أو أرقام على الأقل.",
        "Password mismatch": "كلمتا المرور غير متطابقتين",
        "Password and confirmation do not match.": "كلمة المرور وتأكيدها غير متطابقين.",
        "Pre-approved roster active": "وضع الكشف المعتمد مسبقاً مفعل (مثال: 30501011234567 / Password123)",
        "Open format mode active": "وضع التسجيل المفتوح للأرقام القومية المطابقة (14 رقماً تبدأ بـ 30)",
        "Do not include names, email addresses, or identifying details in feedback.": "يرجى عدم تضمين الأسماء أو البريد الإلكتروني أو أي تفاصيل تكشف الهوية في التعليقات.",
        "EN / عربي": "EN / عربي",
        "Period ended": "انتهت الفترة",
        "AVAILABILITY PERIOD": "فترة الإتاحة",
        "No date limit": "بلا فترة محددة",
        "Active from (YYYY-MM-DD)": "متاح من (YYYY-MM-DD)",
        "Active through (YYYY-MM-DD)": "متاح حتى (YYYY-MM-DD)",
        "Invalid availability period": "فترة إتاحة غير صالحة",
        "Enter both dates or leave both blank.": "أدخل التاريخين معاً أو اتركهما فارغين.",
        "Use YYYY-MM-DD for both dates.": "استخدم التنسيق YYYY-MM-DD للتاريخين.",
        "The start date must be on or before the end date.": "يجب أن يكون تاريخ البداية قبل تاريخ النهاية أو مساوياً له.",
        "Opens on {date}; ratings are unavailable until then.": "تبدأ الإتاحة في {date}؛ لا يمكن إرسال تقييم قبل ذلك.",
        "The rating period ended on {date}.": "انتهت فترة التقييم في {date}.",
        "Admin / Staff only": "للمسؤول / الموظف فقط",
        "Only Admin / Staff can view reports and export summaries.": "يمكن للمسؤول أو الموظف فقط عرض التقارير وتصدير الملخصات.",
        "Demo data only": "بيانات تجريبية فقط",
        "CSV files": "ملفات CSV",
        "Incorrect sign-in": "بيانات الدخول غير صحيحة",
        "Invalid username or password.": "اسم المستخدم أو كلمة المرور غير صحيحة.",
        "Invalid National ID": "الرقم القومي غير صالح",
        "Enter a valid 14-digit National ID starting with 30.": "أدخل رقماً قومياً صالحاً مكوّناً من 14 رقماً ويبدأ بـ 30.",
        "CAMPUS INSIGHTS": "رؤى الحرم الجامعي",
        "Dashboard & Reports": "لوحة المعلومات والتقارير",
        "Reviews & Analysis": "التقييمات والتحليل",
        "Services & Release Controls": "الخدمات والتحكم بالإتاحة",
        "Local demo · No live database": "عرض محلي · لا توجد قاعدة بيانات مباشرة",
        "Go Back": "تسجيل الخروج",
        "Demo workspace": "مساحة العمل التجريبية",
        "Dashboard": "لوحة المعلومات",
        "Reviews": "التقييمات",
        "Add Review": "إضافة تقييم",
        "Services": "الخدمات",
        "TOTAL REVIEWS": "إجمالي التقييمات",
        "Anonymized feedback": "تعليقات مجهولة الهوية",
        "AVERAGE RATING": "متوسط التقييم",
        "Across all services": "لكل الخدمات",
        "POSITIVE SENTIMENT": "المشاعر الإيجابية",
        "SERVICES": "الخدمات",
        "Campus & learning platform": "الحرم والمنصة التعليمية",
        "positive": "إيجابي",
        "negative": "سلبي",
        "Service satisfaction": "الرضا عن الخدمات",
        "Average rating from 1 to 5 · live from demo reviews": "متوسط التقييم من 1 إلى 5 · يتحدث حسب التقييمات",
        "Sentiment breakdown": "توزيع المشاعر",
        "Hybrid labels · model / fallback": "تصنيف هجين · نموذج / بديل",
        "reviews": "تقييمات",
        "Recurring issues & improvement ideas": "المشكلات المتكررة وفرص التحسين",
        "Predefined themes matched against anonymized review text.": "موضوعات محددة مسبقاً مطابقة لنصوص التقييمات المجهولة.",
        "Export Summary": "تصدير الملخص",
        "RECURRING ISSUE": "المشكلة المتكررة",
        "MENTIONS": "مرات الذكر",
        "PREDEFINED IMPROVEMENT SUGGESTION": "اقتراح التحسين",
        "Connection & coverage": "الاتصال والتغطية",
        "Review access-point coverage and peak-hour capacity.": "مراجعة تغطية نقاط الاتصال والسعة خلال أوقات الذروة.",
        "Equipment & availability": "المعدات والتوافر",
        "Prioritize equipment checks and publish availability updates.": "إعطاء الأولوية لفحص المعدات ونشر تحديثات التوافر.",
        "Access & opening hours": "إمكانية الوصول وساعات العمل",
        "Review high-demand hours and communicate capacity options.": "مراجعة أوقات الطلب المرتفع وتوضيح خيارات السعة.",
        "Instructions & feedback": "التعليمات والتغذية الراجعة",
        "Clarify assessment instructions and set feedback expectations.": "توضيح تعليمات التقييم وتحديد مواعيد التغذية الراجعة.",
        "Response time": "زمن الاستجابة",
        "Share expected response windows and review peak-time staffing.": "توضيح زمن الاستجابة المتوقع ومراجعة التغطية في أوقات الذروة.",
        "DATE": "التاريخ",
        "SERVICE": "الخدمة",
        "RATING": "التقييم",
        "SENTIMENT": "المشاعر",
        "ANALYSIS METHOD": "طريقة التحليل",
        "RELEASE STATUS": "حالة الإتاحة",
        "ANONYMIZED REVIEW": "التقييم المجهول",
        "Search": "بحث",
        "All services": "كل الخدمات",
        "All sentiments": "كل المشاعر",
        "Release status": "حالة الإتاحة",
        "All release statuses": "كل حالات الإتاحة",
        "Role: {role} · No student identifiers are stored.": "الدور: {role} · لا يتم حفظ معرّفات الطلاب.",
        "Delete Selected Review": "حذف التقييم المحدد",
        "Select a review": "اختر تقييماً",
        "Choose a review row to delete.": "اختر صف التقييم المراد حذفه.",
        "Delete review": "حذف التقييم",
        "Delete the selected review for {service}? This cannot be undone.": "حذف التقييم المحدد لخدمة {service}؟ لا يمكن التراجع عن ذلك.",
        "Share anonymous feedback": "شارك ملاحظات مجهولة",
        "Help campus and teaching teams identify practical improvements. No student name or email is collected.": "ساعد فرق الحرم والتدريس على تحديد تحسينات عملية. لا يتم جمع أسماء الطلاب أو بريدهم الإلكتروني.",
        "Campus service or learning item": "خدمة جامعية أو مادة تعليمية",
        "Availability: {status}": "الإتاحة: {status}",
        "No services are configured": "لم تتم إضافة خدمات",
        "An administrator can add services before feedback is submitted.": "يمكن للمسؤول إضافة الخدمات قبل إرسال التقييم.",
        "You can submit a rating for this service or learning item.": "يمكنك إرسال تقييم لهذه الخدمة أو المادة التعليمية.",
        "This item cannot be rated before the faculty releases it. Please check again after it becomes active.": "لا يمكن تقييم هذا العنصر قبل أن يتيحه عضو هيئة التدريس. يرجى المحاولة بعد تفعيله.",
        "Your rating": "تقييمك",
        "Feedback (optional)": "ملاحظات (اختياري)",
        "Please avoid names, email addresses, or details that identify a person.": "يرجى تجنب الأسماء أو البريد الإلكتروني أو التفاصيل التي تحدد هوية شخص.",
        "Submit Anonymous Review": "إرسال تقييم مجهول",
        "Service unavailable": "الخدمة غير متاحة",
        "Select an available service.": "اختر خدمة متاحة.",
        "Item not released": "العنصر غير متاح بعد",
        "Invalid rating": "تقييم غير صالح",
        "Choose a rating from 1 to 5.": "اختر تقييماً من 1 إلى 5.",
        "Review submitted": "تم إرسال التقييم",
        "Your anonymous review has been added.": "تمت إضافة تقييمك المجهول.",
        "Privacy & analysis": "الخصوصية والتحليل",
        "Reviews are stored in memory only for this demo. Sentiment is labeled Positive, Neutral, or Negative with an analysis-method label; no personal identifiers are requested.": "تُحفظ التقييمات في الذاكرة لهذا العرض فقط. تُصنف المشاعر إيجابية أو محايدة أو سلبية مع توضيح طريقة التحليل، ولا تُطلب بيانات تعريف شخصية.",
        "Manage campus and learning services": "إدارة خدمات الحرم والمنصة التعليمية",
        "Release controls apply to time-sensitive learning items. Locked items cannot receive new ratings.": "تتحكم الإتاحة بالعناصر التعليمية المرتبطة بموعد. لا يمكن تقييم العناصر المقفلة.",
        "SERVICE / LEARNING ITEM": "الخدمة / المادة التعليمية",
        "AVAILABILITY": "نوع الإتاحة",
        "ADMIN ACTION": "إجراء المسؤول",
        "Release-gated": "مرتبطة بالإتاحة",
        "Standard service": "خدمة دائمة",
        "Set to Locked": "قفل الإتاحة",
        "Set to Released": "إتاحة العنصر",
        "Always open": "متاحة دائماً",
        "Select a service": "اختر خدمة",
        "Choose a service row to remove.": "اختر صف الخدمة المراد إزالته.",
        "Choose a release-gated item first.": "اختر عنصراً مرتبطاً بالإتاحة أولاً.",
        "Not release-gated": "غير مرتبطة بالإتاحة",
        "This service is always open and does not have a release control.": "هذه الخدمة متاحة دائماً ولا تخضع للتحكم بالإتاحة.",
        "Toggle Selected Release": "تبديل إتاحة العنصر",
        "Status changes take effect immediately in review forms and filters.": "تسري تغييرات الحالة فوراً في نماذج التقييم والتصفية.",
        "Add a service or learning item": "إضافة خدمة أو مادة تعليمية",
        "Name": "الاسم",
        "Release-gated learning item": "مادة تعليمية مرتبطة بالإتاحة",
        "Released / Active": "متاح / نشط",
        "Name required": "الاسم مطلوب",
        "Enter a service or learning item name.": "أدخل اسم الخدمة أو المادة التعليمية.",
        "Already exists": "موجودة بالفعل",
        "That service is already in the list.": "هذه الخدمة موجودة بالفعل.",
        "Add Service": "إضافة خدمة",
        "Remove Selected Service": "إزالة الخدمة المحددة",
        "Removing a service also removes its associated demo reviews. Service availability is visible to all roles.": "تؤدي إزالة الخدمة إلى حذف تقييماتها التجريبية أيضاً. حالة الإتاحة ظاهرة لكل الأدوار.",
        "Remove service": "إزالة الخدمة",
        "Remove {service} and its associated demo reviews?": "إزالة {service} وتقييماتها التجريبية؟",
        "Export anonymized Reviews Analyzer summary": "تصدير ملخص محلل التقييمات المجهول",
        "reviews_analyzer_summary.csv": "reviews_analyzer_summary.csv",
        "Export failed": "تعذر التصدير",
        "Could not write the CSV file:\n{error}": "تعذر كتابة ملف CSV:\n{error}",
        "Export complete": "اكتمل التصدير",
        "Anonymized summary exported as CSV.": "تم تصدير الملخص المجهول بصيغة CSV.",
        "Positive": "إيجابي",
        "Neutral": "محايد",
        "Negative": "سلبي",
        "Model (mock)": "نموذج (تجريبي)",
        "Rule-Based Fallback": "بديل قائم على القواعد",
        "Upcoming / Not Yet Released": "قادم / لم يُتح بعد",
        "Library": "المكتبة",
        "Wi-Fi": "شبكة واي فاي",
        "Laboratories": "المختبرات",
        "Classrooms": "القاعات الدراسية",
        "Student Affairs": "شؤون الطلاب",
        "Course Books & Materials": "الكتب والمواد الدراسية",
        "Quizzes": "الاختبارات القصيرة",
        "Assignments": "الواجبات",
        "Midterm Exams": "اختبارات منتصف الفصل",
        "Available to Rate": "متاح للتقييم",
        "Choose an item below and tap Rate to share your anonymous feedback.": "اختر عنصراً من القائمة واضغط «قيّم» لإرسال رأيك بشكل مجهول.",
        "Rate": "قيّم",
        "Not available yet": "غير متاح حالياً",
        "Back to list": "العودة للقائمة",
    },
}


def is_service_released(service: dict[str, Any], today: date | None = None) -> bool:
    """Return whether a service is currently open for ratings."""
    if not service["time_gated"]:
        return True
    if not service.get("released", False):
        return False
    today = today or date.today()
    start = service.get("available_from")
    end = service.get("available_until")
    if start and today < datetime.strptime(start, "%Y-%m-%d").date():
        return False
    if end and today > datetime.strptime(end, "%Y-%m-%d").date():
        return False
    return True


def availability_label(service: dict[str, Any], today: date | None = None) -> str:
    if not service["time_gated"]:
        return "Always open"
    today = today or date.today()
    end = service.get("available_until")
    if end and today > datetime.strptime(end, "%Y-%m-%d").date():
        return "Period ended"
    start = service.get("available_from")
    if start and today < datetime.strptime(start, "%Y-%m-%d").date():
        return LOCKED_LABEL
    return RELEASED_LABEL if service["released"] else LOCKED_LABEL


class ReviewsAnalyzerApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.geometry("1280x820")
        self.minsize(1060, 700)
        self.configure(background=BG)
        database.create_tables()
        database.insert_students()
        database.insert_services()
        database.ensure_default_admin(logic.hash_password("1238"))
        self.role: str | None = None
        self.current_user_id: int | None = None
        self.language = "AR"
        self.require_preapproved_roster = True
        self.student_accounts: dict[str, dict[str, str]] = {}
        self._reload_data()
        self.current_page = "Dashboard"
        self._active_page: str | None = None
        self.page_state: dict[str, dict[str, Any]] = {}
        self._bg_source = None
        self._icon_photo = None
        self._login_logo_photo = None
        self._login_bg_job = None
        self.login_state = {
            "role": "Student",
            "mode": "login",  # "login" | "signup" | "forgot"
            "username": "",
            "password": "",
            "student_id": "",
            "student_password": "",
            "student_password_confirm": "",
            "student_email": "",
            "reset_token_sent": False,
        }
        self._apply_app_icon()
        self._configure_styles()
        self.title(self.tr("Reviews Analyzer"))
        self.show_login()

    def _reload_data(self) -> None:
        raw_services = database.select_service()
        self.services = [{
            "id": s["service_id"], "name": s["service_name"],
            "time_gated": bool(s.get("time_gated", 0)),
            "released": bool(s.get("released", 1)),
            "available_from": s.get("available_from"),
            "available_until": s.get("available_until"),
        } for s in raw_services]
        service_names = {s["service_id"]: s["service_name"] for s in raw_services}
        self.reviews = [{
            "id": r["review_id"], "user_id": r["user_id"], "service_id": r["service_id"],
            "service": service_names.get(r["service_id"], "Unknown"),
            "rating": r["rating"], "sentiment": (r["sentiment"] or "neutral").title(),
            "method": "Rule-Based", "comment": r["feedback"] or "",
            "created": str(r["created_at"])[:10],
        } for r in database.select_reviews()]

    def _apply_app_icon(self) -> None:
        """Load the faculty emblem from logo.png."""
        try:
            if not COLLEGE_LOGO_PATH.is_file():
                raise FileNotFoundError(f"Missing image: {COLLEGE_LOGO_PATH}")
            if Image is not None and ImageTk is not None:
                source = prepare_logo(COLLEGE_LOGO_PATH)
                source.thumbnail((72, 64), Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS)
                self._icon_photo = ImageTk.PhotoImage(source)
            else:
                photo = tk.PhotoImage(file=str(COLLEGE_LOGO_PATH))
                factor = max(1, (max(photo.width(), photo.height()) + 63) // 64)
                self._icon_photo = photo.subsample(factor, factor)
            self.iconphoto(True, self._icon_photo)
        except Exception:
            self._icon_photo = None

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        families = set(tkfont.families(self))
        self.heading_family = (
            "Bahnschrift" if self.language == "EN" and "Bahnschrift" in families else "Segoe UI"
        )
        is_ar = self.language == "AR"
        text_anchor = "e" if is_ar else "w"
        text_justify = "right" if is_ar else "left"

        style.configure(".", font=("Segoe UI", 10), foreground=INK)
        style.configure("TFrame", background=BG)
        style.configure("Panel.TFrame", background=PANEL, relief="solid", borderwidth=1)
        style.configure("FlatPanel.TFrame", background=PANEL, borderwidth=0)
        style.configure("SoftPanel.TFrame", background=SOFT_PANEL, relief="solid", borderwidth=1)
        style.configure("TLabel", background=BG, foreground=INK, anchor=text_anchor, justify=text_justify)
        style.configure("Panel.TLabel", background=PANEL, foreground=INK, anchor=text_anchor, justify=text_justify)
        style.configure("Soft.TLabel", background=SOFT_PANEL, foreground=INK, anchor=text_anchor, justify=text_justify)
        style.configure("Muted.TLabel", background=PANEL, foreground=MUTED, anchor=text_anchor, justify=text_justify)
        style.configure("Title.TLabel", background=PANEL, foreground=INK,
                        font=self.heading_font(20), anchor=text_anchor, justify=text_justify)
        style.configure("CardTitle.TLabel", background=PANEL, foreground=MUTED,
                        font=("Segoe UI Semibold", 9), anchor=text_anchor, justify=text_justify)
        style.configure("KPI.TLabel", background=PANEL, foreground=INK,
                        font=self.heading_font(24), anchor=text_anchor, justify=text_justify)
        style.configure("Brand.TLabel", background=NAVY, foreground="#FFFFFF", font=self.heading_font(15))
        style.configure("Sidebar.TFrame", background=NAVY)
        style.configure("Sidebar.TLabel", background=NAVY, foreground="#CBD5E1",
                        anchor=text_anchor, justify=text_justify)
        style.configure("Topbar.TFrame", background=PANEL)
        style.configure("Nav.TButton", background=NAVY, foreground="#E2E8F0",
                        padding=(14, 11), anchor=text_anchor, borderwidth=0)
        style.map("Nav.TButton", background=[("active", NAVY_HOVER)],
                  foreground=[("active", "#FFFFFF")])
        style.configure("ActiveNav.TButton", background=NAVY_HOVER, foreground="#FFFFFF",
                        padding=(14, 11), anchor=text_anchor, borderwidth=0, font=("Segoe UI Semibold", 10))
        style.configure("Primary.TButton", background=TEAL, foreground="#FFFFFF",
                        padding=(16, 10), borderwidth=0, font=("Segoe UI Semibold", 10))
        style.map("Primary.TButton", background=[("active", TEAL_DARK), ("disabled", "#94A3B8")])
        style.configure("Secondary.TButton", background="#E2E8F0", foreground=INK,
                        padding=(13, 9), borderwidth=0)
        style.map("Secondary.TButton", background=[("active", "#CBD5E1")])
        style.configure("Danger.TButton", background=RED_PALE, foreground=RED,
                        padding=(12, 8), borderwidth=0, font=("Segoe UI Semibold", 9))
        style.map("Danger.TButton", background=[("active", "#FECACA")])
        style.configure("TEntry", padding=8, fieldbackground="#FFFFFF", justify=text_justify)
        style.configure("TCombobox", padding=7, fieldbackground="#FFFFFF", justify=text_justify)
        style.configure("Treeview", background="#FFFFFF", fieldbackground="#FFFFFF",
                        foreground=INK, rowheight=34, bordercolor=LINE, borderwidth=1)
        style.configure("Treeview.Heading", background="#F1F5F9", foreground=MUTED,
                        font=("Segoe UI Semibold", 9), padding=(9, 9), relief="flat")
        style.map("Treeview", background=[("selected", TEAL_PALE)],
                  foreground=[("selected", INK)])
        style.configure("TLabelframe", background=PANEL, bordercolor=LINE)
        style.configure("TLabelframe.Label", background=PANEL, foreground=INK,
                        font=("Segoe UI Semibold", 10))
        style.configure("TCheckbutton", background=PANEL, foreground=INK)

        # Login screen styles (high contrast & clean geometry)
        style.configure("Login.TFrame", background=LOGIN_CARD)
        style.configure("LoginSubBox.TFrame", background=LOGIN_FIELD_BG, relief="solid", borderwidth=1)
        style.configure("LoginTitle.TLabel", background=LOGIN_CARD, foreground="#FFFFFF",
                        font=self.heading_font(21), anchor=text_anchor, justify=text_justify)
        style.configure("LoginSub.TLabel", background=LOGIN_CARD, foreground="#CBD5E1",
                        font=("Segoe UI", 10), anchor=text_anchor, justify=text_justify)
        style.configure("LoginField.TLabel", background=LOGIN_CARD, foreground="#FDBA74",
                        font=("Segoe UI Semibold", 9), anchor=text_anchor, justify=text_justify)
        style.configure("LoginMuted.TLabel", background=LOGIN_CARD, foreground="#94A3B8",
                        font=("Segoe UI", 9), anchor=text_anchor, justify=text_justify)
        style.configure("LoginInfo.TLabel", background=LOGIN_FIELD_BG, foreground="#E2E8F0",
                        font=("Segoe UI", 9), anchor=text_anchor, justify=text_justify)
        style.configure("LoginEntry.TEntry", padding=8, fieldbackground=LOGIN_FIELD_BG,
                        foreground="#FFFFFF", justify=text_justify)
        style.configure("Accent.TButton", background=ACCENT, foreground="#FFFFFF",
                        padding=(16, 10), borderwidth=0, font=("Segoe UI Semibold", 10))
        style.map("Accent.TButton", background=[("active", ACCENT_HOVER), ("disabled", "#78350F")])
        style.configure("ModeTab.TButton", background=LOGIN_FIELD_BG, foreground="#CBD5E1",
                        padding=(10, 7), borderwidth=0, font=("Segoe UI", 9))
        style.map("ModeTab.TButton", background=[("active", LOGIN_BORDER)],
                  foreground=[("active", "#FFFFFF")])
        style.configure("ActiveModeTab.TButton", background=ACCENT, foreground="#FFFFFF",
                        padding=(10, 7), borderwidth=0, font=("Segoe UI Semibold", 9))

    def tr(self, text: str) -> str:
        return TRANSLATIONS.get(self.language, {}).get(text, text)

    def service_label(self, name: str) -> str:
        return self.tr(name)

    def heading_font(self, size: int) -> tuple[str, int, str]:
        return (self.heading_family, size, "bold")

    def _service_unavailable_message(self, service: dict[str, Any]) -> str:
        status = availability_label(service)
        if status == "Period ended":
            return self.tr("The rating period ended on {date}.").format(
                date=service["available_until"]
            )
        start = service.get("available_from")
        if start and date.today() < datetime.strptime(start, "%Y-%m-%d").date():
            return self.tr("Opens on {date}; ratings are unavailable until then.").format(
                date=start
            )
        return self.tr(
            "This item cannot be rated before the faculty releases it. Please check again after it becomes active."
        )

    def toggle_language(self) -> None:
        if self.role is None:
            self._capture_login_state()
        else:
            self._capture_page_state()
        self.language = "EN" if self.language == "AR" else "AR"
        self.title(self.tr("Reviews Analyzer"))
        self._configure_styles()
        if self.role is None:
            self.show_login()
            return
        page = self.current_page
        self._build_shell()
        self.show_page(page)

    def _capture_login_state(self) -> None:
        if self.role is not None or not hasattr(self, "login_role_var"):
            return
        self.login_state.update({
            "role": self._selected_login_role(),
            "username": self.login_username_var.get() if hasattr(self, "login_username_var") else "",
            "password": self.login_password_var.get() if hasattr(self, "login_password_var") else "",
            "student_id": self.login_student_var.get() if hasattr(self, "login_student_var") else "",
            "student_password": self.student_password_var.get() if hasattr(self, "student_password_var") else "",
            "student_password_confirm": self.student_confirm_var.get() if hasattr(self, "student_confirm_var") else "",
            "student_email": self.student_email_var.get() if hasattr(self, "student_email_var") else "",
        })

    def _set_login_background(self, width: int, height: int) -> None:
        """Draw the campus photo (college.jpg), scaled to cover the login window."""
        if getattr(self, "_login_bg_size", None) == (width, height):
            return
        self._login_bg_size = (width, height)
        canvas = self.login_canvas
        canvas.delete("backdrop")
        try:
            if not CAMPUS_BG_PATH.is_file():
                raise FileNotFoundError(f"Missing image: {CAMPUS_BG_PATH}")
            if Image is not None and ImageTk is not None:
                if self._bg_source is None:
                    self._bg_source = Image.open(CAMPUS_BG_PATH).convert("RGB")
                    # Gentle enhancement helps edges without pretending to restore missing detail.
                    self._bg_source = ImageEnhance.Sharpness(self._bg_source).enhance(1.18)
                    self._bg_source = ImageEnhance.Contrast(self._bg_source).enhance(1.04)
                source = self._bg_source
                scale = max(width / source.width, height / source.height)
                size = (max(1, round(source.width * scale)), max(1, round(source.height * scale)))
                img = source.resize(size, Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS)
                left = max(0, (size[0] - width) // 2)
                top = max(0, (size[1] - height) // 2)
                img = img.crop((left, top, left + width, top + height))
                self._login_bg_photo = ImageTk.PhotoImage(img)
            else:
                # Plain Tk can only load PNG/GIF directly; install Pillow (pip install pillow)
                # to use a JPG background with proper cover-scaling.
                self._login_bg_photo = tk.PhotoImage(file=str(CAMPUS_BG_PATH))
            canvas.create_image(0, 0, anchor="nw", image=self._login_bg_photo, tags="backdrop")
            canvas.tag_lower("backdrop")
        except Exception:
            canvas.configure(background=LOGIN_BG)

    def show_login(self) -> None:
        self.role = None
        self._active_page = None
        if self._login_bg_job is not None:
            try:
                self.after_cancel(self._login_bg_job)
            except tk.TclError:
                pass
            self._login_bg_job = None
        for child in self.winfo_children():
            child.destroy()

        is_ar = self.language == "AR"
        side = "e" if is_ar else "w"
        justify = "right" if is_ar else "left"

        canvas = tk.Canvas(self, background=LOGIN_BG, highlightthickness=0, borderwidth=0)
        canvas.pack(fill="both", expand=True)
        self.login_canvas = canvas
        self._login_bg_size = None
        self._login_bg_photo = None

        # Load the faculty logo from logo.png.
        logo_item = None
        self._login_logo_photo = None
        try:
            if Image is not None and ImageTk is not None:
                logo = prepare_logo(COLLEGE_LOGO_PATH)
                logo.thumbnail((64, 64), Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS)
                self._login_logo_photo = ImageTk.PhotoImage(logo)
            else:
                self._login_logo_photo = tk.PhotoImage(file=str(COLLEGE_LOGO_PATH))
                if self._login_logo_photo.width() > 72:
                    factor = max(1, round(self._login_logo_photo.width() / 64))
                    self._login_logo_photo = self._login_logo_photo.subsample(factor, factor)
            logo_item = canvas.create_image(34, 34, image=self._login_logo_photo, anchor="nw")
        except Exception:
            self._login_logo_photo = None

        header_anchor = "ne" if is_ar else "nw"
        title_item = canvas.create_text(
            0, 0, text=self.tr("Campus Reviews Analyzer"), fill="#FFFFFF",
            font=self.heading_font(26), anchor=header_anchor,
        )
        subtitle_item = canvas.create_text(
            0, 0, text=self.tr("Privacy-first insight for better learning"),
            fill="#94A3B8", font=("Segoe UI", 11), anchor=header_anchor,
        )
        lang_button = ttk.Button(
            canvas, text=self.tr("EN / عربي"), style="Accent.TButton",
            command=self.toggle_language,
        )
        lang_window = canvas.create_window(
            0, 0, window=lang_button, anchor="nw" if is_ar else "ne"
        )
        footer_item = canvas.create_text(
            0, 0,
            text=f"{self.tr('Demo data only')}  ·  {self.tr('Do not include names, email addresses, or identifying details in feedback.')}",
            fill="#94A3B8", font=("Segoe UI", 9), anchor="s",
        )

        # Centered authentication card
        outer = ttk.Frame(canvas, style="Login.TFrame", relief="solid", borderwidth=1)
        card_window = canvas.create_window(0, 0, window=outer, anchor="center", width=520)
        tk.Frame(outer, background=ACCENT, height=4).pack(fill="x")

        center = ttk.Frame(outer, style="Login.TFrame", padding=(32, 24))
        center.pack(fill="both", expand=True)

        ttk.Label(center, text=self.tr("Welcome"), style="LoginTitle.TLabel").pack(anchor=side)
        ttk.Label(
            center,
            text=self.tr("Choose a role and authenticate to explore Reviews Analyzer."),
            style="LoginSub.TLabel", wraplength=445,
        ).pack(anchor=side, pady=(4, 14))

        ttk.Label(center, text=self.tr("Continue as"), style="LoginField.TLabel").pack(anchor=side, pady=(0, 5))
        role_key = "Admin / Staff" if self.login_state["role"] == "Admin" else "Student"
        self.login_role_var = tk.StringVar(value=self.tr(role_key))
        self.login_role_box = ttk.Combobox(
            center,
            textvariable=self.login_role_var,
            values=(self.tr("Student"), self.tr("Admin / Staff")),
            state="readonly",
        )
        self.login_role_box.pack(fill="x", pady=(0, 14))
        self.login_role_box.bind("<<ComboboxSelected>>", self._on_login_role_changed)

        # ---- Admin Sign-In Section (No exposed credentials on screen) ----
        self.admin_section = ttk.Frame(center, style="Login.TFrame")
        ttk.Label(self.admin_section, text=self.tr("Admin / Staff sign-in"), style="LoginSub.TLabel").pack(
            anchor=side, pady=(0, 10)
        )
        ttk.Label(self.admin_section, text=self.tr("Username"), style="LoginField.TLabel").pack(anchor=side)
        self.login_username_var = tk.StringVar(value=self.login_state["username"])
        ttk.Entry(
            self.admin_section, textvariable=self.login_username_var, style="LoginEntry.TEntry"
        ).pack(fill="x", pady=(4, 10))

        ttk.Label(self.admin_section, text=self.tr("Password"), style="LoginField.TLabel").pack(anchor=side)
        self.login_password_var = tk.StringVar(value=self.login_state["password"])
        ttk.Entry(
            self.admin_section, textvariable=self.login_password_var, show="•", style="LoginEntry.TEntry"
        ).pack(fill="x", pady=(4, 14))

        ttk.Button(
            self.admin_section, text=self.tr("Sign In"), style="Accent.TButton",
            command=self._verify_admin_login,
        ).pack(fill="x")

        # ---- Student Section (Sign In / Create Password / Forgot Password) ----
        self.student_section = ttk.Frame(center, style="Login.TFrame")

        mode_bar = ttk.Frame(self.student_section, style="Login.TFrame")
        mode_bar.pack(fill="x", pady=(0, 12))
        self.mode_buttons: dict[str, ttk.Button] = {}
        for idx, (mode_key, mode_label) in enumerate((
            ("login", "Sign In"),
            ("signup", "Create Password"),
            ("forgot", "Forgot Password"),
        )):
            btn = ttk.Button(
                mode_bar,
                text=self.tr(mode_label),
                style="ModeTab.TButton",
                command=lambda m=mode_key: self._set_student_mode(m),
            )
            btn.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 4, 0))
            mode_bar.columnconfigure(idx, weight=1)
            self.mode_buttons[mode_key] = btn

        # Shared National ID field for student flows
        ttk.Label(self.student_section, text=self.tr("National ID"), style="LoginField.TLabel").pack(anchor=side)
        self.login_student_var = tk.StringVar(value=self.login_state["student_id"])
        ttk.Entry(
            self.student_section, textvariable=self.login_student_var, style="LoginEntry.TEntry"
        ).pack(fill="x", pady=(4, 10))

        # Mode A: Student Sign In
        self.student_login_box = ttk.Frame(self.student_section, style="Login.TFrame")
        ttk.Label(
            self.student_login_box,
            text=self.tr("Sign in with your verified student account. Your National ID is never linked to submitted reviews."),
            style="LoginMuted.TLabel", wraplength=445, justify=justify,
        ).pack(anchor=side, pady=(0, 8))
        ttk.Label(self.student_login_box, text=self.tr("Password"), style="LoginField.TLabel").pack(anchor=side)
        self.student_password_var = tk.StringVar(value=self.login_state["student_password"])
        ttk.Entry(
            self.student_login_box, textvariable=self.student_password_var, show="•", style="LoginEntry.TEntry"
        ).pack(fill="x", pady=(4, 12))
        ttk.Button(
            self.student_login_box, text=self.tr("Sign In"), style="Accent.TButton",
            command=self._verify_student_login,
        ).pack(fill="x")

        # Mode B: Student Create Password (Sign Up)
        self.student_signup_box = ttk.Frame(self.student_section, style="Login.TFrame")
        ttk.Label(
            self.student_signup_box,
            text=self.tr("Set a password for your student account. Once created, you can sign in anytime using your National ID and password."),
            style="LoginMuted.TLabel", wraplength=445, justify=justify,
        ).pack(anchor=side, pady=(0, 8))
        ttk.Label(self.student_signup_box, text=self.tr("University / Contact Email"), style="LoginField.TLabel").pack(anchor=side)
        self.student_email_var = tk.StringVar(value=self.login_state["student_email"])
        ttk.Entry(
            self.student_signup_box, textvariable=self.student_email_var, style="LoginEntry.TEntry"
        ).pack(fill="x", pady=(4, 8))

        ttk.Label(self.student_signup_box, text=self.tr("Password"), style="LoginField.TLabel").pack(anchor=side)
        self.student_new_pass_var = tk.StringVar(value=self.login_state["student_password"])
        ttk.Entry(
            self.student_signup_box, textvariable=self.student_new_pass_var, show="•", style="LoginEntry.TEntry"
        ).pack(fill="x", pady=(4, 8))

        ttk.Label(self.student_signup_box, text=self.tr("Confirm Password"), style="LoginField.TLabel").pack(anchor=side)
        self.student_confirm_var = tk.StringVar(value=self.login_state["student_password_confirm"])
        ttk.Entry(
            self.student_signup_box, textvariable=self.student_confirm_var, show="•", style="LoginEntry.TEntry"
        ).pack(fill="x", pady=(4, 12))

        ttk.Button(
            self.student_signup_box, text=self.tr("Save Password"), style="Accent.TButton",
            command=self._create_student_account,
        ).pack(fill="x")

        # Mode C: Forgot Password
        self.student_forgot_box = ttk.Frame(self.student_section, style="Login.TFrame")
        ttk.Label(
            self.student_forgot_box,
            text=self.tr("Enter your National ID and registered email to receive a reset token/link and set a new password."),
            style="LoginMuted.TLabel", wraplength=445, justify=justify,
        ).pack(anchor=side, pady=(0, 8))
        ttk.Label(self.student_forgot_box, text=self.tr("University / Contact Email"), style="LoginField.TLabel").pack(anchor=side)
        self.forgot_email_var = tk.StringVar(value=self.login_state["student_email"])
        ttk.Entry(
            self.student_forgot_box, textvariable=self.forgot_email_var, style="LoginEntry.TEntry"
        ).pack(fill="x", pady=(4, 8))

        self.reset_notice_label = ttk.Label(
            self.student_forgot_box, text="", style="LoginInfo.TLabel", wraplength=445, justify=justify
        )
        self.reset_notice_label.pack(anchor=side, pady=(0, 8))

        ttk.Label(self.student_forgot_box, text=self.tr("New Password"), style="LoginField.TLabel").pack(anchor=side)
        self.forgot_new_pass_var = tk.StringVar()
        ttk.Entry(
            self.student_forgot_box, textvariable=self.forgot_new_pass_var, show="•", style="LoginEntry.TEntry"
        ).pack(fill="x", pady=(4, 8))

        ttk.Label(self.student_forgot_box, text=self.tr("Confirm Password"), style="LoginField.TLabel").pack(anchor=side)
        self.forgot_confirm_pass_var = tk.StringVar()
        ttk.Entry(
            self.student_forgot_box, textvariable=self.forgot_confirm_pass_var, show="•", style="LoginEntry.TEntry"
        ).pack(fill="x", pady=(4, 10))

        forgot_btns = ttk.Frame(self.student_forgot_box, style="Login.TFrame")
        forgot_btns.pack(fill="x")
        ttk.Button(
            forgot_btns, text=self.tr("Send Reset Link"), style="Secondary.TButton",
            command=self._send_reset_link,
        ).pack(side="left", expand=True, fill="x", padx=(0, 6))
        ttk.Button(
            forgot_btns, text=self.tr("Update Password"), style="Accent.TButton",
            command=self._complete_password_reset,
        ).pack(side="left", expand=True, fill="x", padx=(6, 0))


        self.admin_section.pack(fill="x")
        self.student_section.pack(fill="x")
        self._sync_login_role_visibility()
        self._set_student_mode(self.login_state.get("mode", "login"))

        def layout(event: Any = None) -> None:
            del event
            width, height = canvas.winfo_width(), canvas.winfo_height()
            if width < 100 or height < 100:
                return
            margin = 40
            if is_ar:
                canvas.coords(title_item, width - margin - (72 if logo_item is not None else 0), 26)
                canvas.coords(subtitle_item, width - margin - (72 if logo_item is not None else 0), 66)
                canvas.coords(lang_window, margin, 32)
            else:
                canvas.coords(title_item, margin + (72 if logo_item is not None else 0), 26)
                canvas.coords(subtitle_item, margin + (72 if logo_item is not None else 0), 66)
                canvas.coords(lang_window, width - margin, 32)
            if logo_item is not None:
                canvas.coords(logo_item, width - 92 if is_ar else 34, 24)
            canvas.coords(card_window, width / 2, max(height / 2 + 20, 290))
            canvas.coords(footer_item, width / 2, height - 12)
            if self._login_bg_job is not None:
                try:
                    self.after_cancel(self._login_bg_job)
                except tk.TclError:
                    pass
            self._login_bg_job = self.after(
                50, lambda: self._set_login_background(width, height)
            )

        canvas.bind("<Configure>", layout)

    def _toggle_roster_mode(self) -> None:
        self.require_preapproved_roster = not self.require_preapproved_roster
        self.show_login()

    def _selected_login_role(self) -> str:
        if self.role is None and hasattr(self, "login_role_var"):
            if self.login_role_var.get() == self.tr("Admin / Staff"):
                return "Admin"
        return "Student"

    def _on_login_role_changed(self, *args: Any) -> None:
        del args
        self.login_state["role"] = self._selected_login_role()
        self._sync_login_role_visibility()

    def _sync_login_role_visibility(self) -> None:
        if self._selected_login_role() == "Admin":
            self.student_section.pack_forget()
            self.admin_section.pack(fill="x")
        else:
            self.admin_section.pack_forget()
            self.student_section.pack(fill="x")

    def _set_student_mode(self, mode: str) -> None:
        self.login_state["mode"] = mode
        for key, btn in self.mode_buttons.items():
            btn.configure(style="ActiveModeTab.TButton" if key == mode else "ModeTab.TButton")
        self.student_login_box.pack_forget()
        self.student_signup_box.pack_forget()
        self.student_forgot_box.pack_forget()
        if mode == "login":
            self.student_login_box.pack(fill="x")
        elif mode == "signup":
            self.student_signup_box.pack(fill="x")
        elif mode == "forgot":
            self.student_forgot_box.pack(fill="x")

    def _validate_student_national_id(self, national_id: str, check_roster: bool = False) -> bool:
        if re.fullmatch(NATIONAL_ID_PATTERN, national_id) is None:
            messagebox.showerror(
                self.tr("Invalid National ID"),
                self.tr("Enter a valid 14-digit National ID starting with 30."),
                parent=self,
            )
            return False
        if check_roster and self.require_preapproved_roster:
            if database.check_student(national_id) is None:
                messagebox.showerror(
                    self.tr("Not on approved roster"),
                    self.tr("This National ID is not in the pre-approved faculty roster. Please contact Student Affairs."),
                    parent=self,
                )
                return False
        return True

    def _validate_new_password(self, password: str, confirm: str) -> bool:
        if len(password) < 6:
            messagebox.showerror(
                self.tr("Weak password"),
                self.tr("Password must be at least 6 characters long."),
                parent=self,
            )
            return False
        if password != confirm:
            messagebox.showerror(
                self.tr("Password mismatch"),
                self.tr("Password and confirmation do not match."),
                parent=self,
            )
            return False
        return True

    def _verify_admin_login(self) -> None:
        username = self.login_username_var.get().strip()
        password = self.login_password_var.get()
        user = logic.login_admin(username, password)
        if user is None:
            messagebox.showerror(self.tr("Incorrect sign-in"),
                                 self.tr("Invalid username or password."), parent=self)
            return
        self.current_user_id = user["user_id"]
        self.login_username_var.set("")
        self.login_password_var.set("")
        self.enter_app("Admin")

    @staticmethod
    def _verify_password(password: str, account: dict[str, str]) -> bool:
        try:
            salt = bytes.fromhex(account["salt"])
            expected = bytes.fromhex(account["password_hash"])
        except (KeyError, ValueError):
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310_000)
        return hmac.compare_digest(actual, expected)

    def _verify_student_login(self) -> None:
        national_id = self.login_student_var.get().strip()
        password = self.student_password_var.get()
        if not self._validate_student_national_id(national_id, check_roster=True):
            return
        user = logic.login_student(national_id, password)
        if user is None:
            messagebox.showerror(self.tr("Incorrect sign-in"),
                                 self.tr("Invalid username or password."), parent=self)
            return
        self.current_user_id = user["user_id"]
        self.login_student_var.set("")
        self.student_password_var.set("")
        self.enter_app("Student")

    def _create_student_account(self) -> None:
        national_id = self.login_student_var.get().strip()
        email = self.student_email_var.get().strip()
        password = self.student_new_pass_var.get()
        confirm = self.student_confirm_var.get()
        if not self._validate_student_national_id(national_id, check_roster=True):
            return
        result = logic.create_student_account(national_id, email, password, confirm)
        if result != "OK":
            messagebox.showerror(self.tr("Account not created"), result, parent=self)
            return
        self.student_new_pass_var.set("")
        self.student_confirm_var.set("")
        messagebox.showinfo(self.tr("Account Created"),
                            self.tr("Your student password has been saved. You can sign in now."),
                            parent=self)
        self._set_student_mode("login")

    def _send_reset_link(self) -> None:
        national_id = self.login_student_var.get().strip()
        email = self.forgot_email_var.get().strip().lower()
        if not self._validate_student_national_id(national_id, check_roster=True):
            return
        account = self.student_accounts.get(national_id)
        if account is None:
            messagebox.showerror(
                self.tr("Account not found"),
                self.tr("No student account found for this National ID yet. Create a password first."),
                parent=self,
            )
            return
        if not email or email != account.get("email", "").lower():
            messagebox.showerror(
                self.tr("Email mismatch"),
                self.tr("Enter the email address registered with this National ID."),
                parent=self,
            )
            return

        messagebox.showwarning(
            self.tr("Password reset unavailable"),
            "Email reset is not configured yet. Connect an authenticated email service and a server-side, expiring reset-token flow before enabling password reset.",
            parent=self,
        )

    def _complete_password_reset(self) -> None:
        messagebox.showwarning(
            self.tr("Password reset unavailable"),
            "A password cannot be changed here until a real emailed, time-limited reset token has been verified by a backend service.",
            parent=self,
        )


    def enter_app(self, role: str) -> None:
        self._reload_data()
        self.role = role if role in ("Admin", "Student") else "Student"
        self._build_shell()
        self.show_page("Dashboard" if self.role == "Admin" else "Rate")

    def _build_shell(self) -> None:
        for child in self.winfo_children():
            child.destroy()
        self._active_page = None
        is_ar = self.language == "AR"
        side = "e" if is_ar else "w"

        shell = ttk.Frame(self)
        shell.pack(fill="both", expand=True)

        self.sidebar = ttk.Frame(shell, style="Sidebar.TFrame", width=250 if is_ar else 228)
        self.sidebar.pack(side="right" if is_ar else "left", fill="y")
        self.sidebar.pack_propagate(False)

        brand_row = ttk.Frame(self.sidebar, style="Sidebar.TFrame")
        brand_row.pack(fill="x", padx=14, pady=(20, 8))
        if self._icon_photo is not None:
            icon_lbl = tk.Label(brand_row, image=self._icon_photo, background=NAVY)
            icon_lbl.pack(side="right" if is_ar else "left", padx=(0 if is_ar else 8, 8 if is_ar else 0))
        ttk.Label(
            brand_row, text=self.tr("Reviews Analyzer"), style="Brand.TLabel"
        ).pack(side="right" if is_ar else "left")

        ttk.Label(
            self.sidebar, text=self.tr("CAMPUS INSIGHTS"), style="Sidebar.TLabel",
            font=("Segoe UI Semibold", 8), padding=(18, 20, 12, 8),
        ).pack(anchor=side)

        if self.role == "Admin":
            nav_items = [
                ("Dashboard & Reports", "Dashboard"),
                ("Reviews & Analysis", "Reviews"),
                ("Services & Release Controls", "Services"),
            ]
        else:
            nav_items = [("Available to Rate", "Rate")]

        self.nav_buttons: dict[str, ttk.Button] = {}
        for label, page in nav_items:
            btn = ttk.Button(
                self.sidebar, text=self.tr(label), style="Nav.TButton",
                command=lambda selected=page: self.show_page(selected),
            )
            btn.pack(fill="x", padx=8, pady=2)
            self.nav_buttons[page] = btn

        ttk.Frame(self.sidebar, style="Sidebar.TFrame").pack(fill="both", expand=True)
        ttk.Label(
            self.sidebar, text=self.tr("Local demo · No live database"), style="Sidebar.TLabel",
            wraplength=195, padding=(16, 12),
        ).pack(anchor=side)

        main = ttk.Frame(shell)
        main.pack(side="left" if is_ar else "right", fill="both", expand=True)

        self.topbar = ttk.Frame(main, style="Topbar.TFrame", padding=(24, 14))
        self.topbar.pack(fill="x")
        self.page_heading = ttk.Label(self.topbar, text="", style="Title.TLabel")
        self.page_heading.pack(side="right" if is_ar else "left")

        ttk.Button(
            self.topbar, text=self.tr("EN / عربي"), style="Primary.TButton",
            command=self.toggle_language,
        ).pack(side="left" if is_ar else "right", padx=(0 if is_ar else 12, 12 if is_ar else 0))
        ttk.Button(
            self.topbar, text=self.tr("Go Back"), style="Danger.TButton",
            command=self.show_login,
        ).pack(side="left" if is_ar else "right", padx=(12 if is_ar else 0, 0 if is_ar else 12))
        ttk.Label(
            self.topbar,
            text=f"{self.tr('Admin / Staff') if self.role == 'Admin' else self.tr('Student')}  ·  {self.tr('Demo workspace')}",
            style="Muted.TLabel",
            padding=(10, 0),
        ).pack(side="left" if is_ar else "right")

        self.content_shell = ttk.Frame(main)
        self.content_shell.pack(fill="both", expand=True)
        self.page_canvas = tk.Canvas(
            self.content_shell,
            background=BG,
            borderwidth=0,
            highlightthickness=0,
            yscrollincrement=12,
        )
        self.page_scrollbar = ttk.Scrollbar(
            self.content_shell, orient="vertical", command=self.page_canvas.yview
        )
        self.page_canvas.configure(yscrollcommand=self.page_scrollbar.set)
        self.page_canvas.pack(side="left", fill="both", expand=True)
        self.page_scrollbar.pack(side="right", fill="y")
        self.page_area = ttk.Frame(self.page_canvas, padding=(24, 20))
        self._page_window = self.page_canvas.create_window(
            (0, 0), window=self.page_area, anchor="nw"
        )
        self.page_area.bind("<Configure>", self._update_scroll_region, add="+")
        self.page_canvas.bind("<Configure>", self._resize_page_window, add="+")
        self.page_canvas.bind("<MouseWheel>", self._on_mousewheel, add="+")
        self.page_canvas.bind("<Button-4>", self._on_mousewheel, add="+")
        self.page_canvas.bind("<Button-5>", self._on_mousewheel, add="+")

    def _update_scroll_region(self, *args: Any) -> None:
        del args
        if hasattr(self, "page_canvas"):
            self.page_canvas.configure(scrollregion=self.page_canvas.bbox("all"))

    def _resize_page_window(self, event: tk.Event[Any]) -> None:
        self.page_canvas.itemconfigure(self._page_window, width=event.width)

    def _on_mousewheel(self, event: tk.Event[Any]) -> str:
        if getattr(event, "num", None) == 4:
            amount = -3
        elif getattr(event, "num", None) == 5:
            amount = 3
        else:
            delta = getattr(event, "delta", 0)
            amount = -int(delta / 120) * 3
            if amount == 0 and delta:
                amount = -1 if delta > 0 else 1
        if amount:
            target = event.widget if isinstance(event.widget, ttk.Treeview) else self.page_canvas
            target.yview_scroll(amount, "units")
        return "break"

    def _bind_page_mousewheel(self) -> None:
        self.page_area.bind("<MouseWheel>", self._on_mousewheel, add="+")
        self.page_area.bind("<Button-4>", self._on_mousewheel, add="+")
        self.page_area.bind("<Button-5>", self._on_mousewheel, add="+")
        pending = list(self.page_area.winfo_children())
        while pending:
            widget = pending.pop()
            widget.bind("<MouseWheel>", self._on_mousewheel, add="+")
            widget.bind("<Button-4>", self._on_mousewheel, add="+")
            widget.bind("<Button-5>", self._on_mousewheel, add="+")
            pending.extend(widget.winfo_children())

    def _tree_with_scrollbar(
        self,
        parent: tk.Widget,
        *,
        columns: tuple[str, ...],
        show: str = "headings",
        height: int = 10,
        selectmode: str = "browse",
    ) -> tuple[ttk.Frame, ttk.Treeview]:
        container = ttk.Frame(parent, style="FlatPanel.TFrame")
        tree = ttk.Treeview(
            container, columns=columns, show=show, height=height, selectmode=selectmode
        )
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        return container, tree

    def _capture_page_state(self) -> None:
        page = self._active_page
        if page == "Reviews" and hasattr(self, "review_filter_vars"):
            saved = {key: value.get() for key, value in self.review_filter_vars.items()}
            service_value = saved["service"]
            if service_value == self.tr("All services"):
                service_value = "All services"
            else:
                service_value = next(
                    (service["name"] for service in self.services
                     if self.service_label(service["name"]) == service_value),
                    service_value,
                )
            sentiment_value = next(
                (label for label in ("All sentiments", "Positive", "Neutral", "Negative")
                 if self.tr(label) == saved["sentiment"]),
                saved["sentiment"],
            )
            release_value = next(
                (label for label in ("All release statuses", RELEASED_LABEL, LOCKED_LABEL, "Period ended", "Always open")
                 if self.tr(label) == saved["availability"]),
                saved["availability"],
            )
            self.page_state[page] = {
                "search": saved["search"],
                "service": service_value,
                "sentiment": sentiment_value,
                "availability": release_value,
            }
        elif page == "Add Review" and hasattr(self, "add_review_comment"):
            service_value = self.add_review_service_var.get()
            service_value = next(
                (service["name"] for service in self.services
                 if self.service_label(service["name"]) == service_value),
                service_value,
            )
            self.page_state[page] = {
                "service": service_value,
                "rating": self.add_review_rating_var.get(),
                "comment": self.add_review_comment.get("1.0", "end-1c"),
            }
        elif page == "Services" and hasattr(self, "service_name_var"):
            selection = self.service_tree.selection()
            selected_name = ""
            if selection:
                index = int(selection[0])
                if 0 <= index < len(self.services):
                    selected_name = self.services[index]["name"]
            self.page_state[page] = {
                "name": self.service_name_var.get(),
                "gated": self.service_gated_var.get(),
                "released": self.service_released_var.get(),
                "available_from": self.service_available_from_var.get(),
                "available_until": self.service_available_until_var.get(),
                "selected": selected_name,
            }

    def show_page(self, page: str) -> None:
        if page in ("Dashboard", "Reviews", "Services") and self.role != "Admin":
            return
        if page in ("Rate", "Add Review") and self.role != "Student":
            return
        self._capture_page_state()
        self.current_page = page
        if hasattr(self, "nav_buttons"):
            for key, btn in self.nav_buttons.items():
                btn.configure(style="ActiveNav.TButton" if key == page else "Nav.TButton")
        for child in self.page_area.winfo_children():
            child.destroy()
        self.page_canvas.yview_moveto(0)
        title = {
            "Dashboard": "Dashboard & Reports",
            "Reviews": "Reviews & Analysis",
            "Add Review": "Add Review",
            "Rate": "Available to Rate",
            "Services": "Services & Release Controls",
        }.get(page, page)
        self.page_heading.configure(text=self.tr(title))
        if page == "Dashboard":
            self._render_dashboard()
        elif page == "Reviews":
            self._render_reviews()
        elif page == "Rate":
            self._render_rate_list()
        elif page == "Add Review":
            self._render_add_review()
        elif page == "Services":
            self._render_services()
        self._active_page = page
        self._bind_page_mousewheel()
        self._update_scroll_region()

    def _panel(self, parent: tk.Widget, padding: int = 18) -> ttk.Frame:
        return ttk.Frame(parent, style="Panel.TFrame", padding=padding)

    def _subheading(self, parent: tk.Widget, title: str, subtitle: str | None = None) -> None:
        side = "e" if self.language == "AR" else "w"
        ttk.Label(parent, text=self.tr(title), style="CardTitle.TLabel").pack(anchor=side)
        if subtitle:
            ttk.Label(parent, text=self.tr(subtitle), style="Muted.TLabel").pack(anchor=side, pady=(4, 0))

    def _render_dashboard(self) -> None:
        is_ar = self.language == "AR"
        side = "e" if is_ar else "w"
        total = len(self.reviews)
        average = sum(review["rating"] for review in self.reviews) / total if total else 0
        positive = sum(review["sentiment"] == "Positive" for review in self.reviews)
        negative = sum(review["sentiment"] == "Negative" for review in self.reviews)

        cards = ttk.Frame(self.page_area)
        cards.pack(fill="x", pady=(0, 16))
        kpis = [
            ("TOTAL REVIEWS", str(total), "Anonymized feedback"),
            ("AVERAGE RATING", f"{average:.1f} / 5" if total else "—", "Across all services"),
            ("POSITIVE SENTIMENT", f"{round(positive / total * 100)}%" if total else "—",
             f"{positive} {self.tr('positive')} · {negative} {self.tr('negative')}"),
            ("SERVICES", str(len(self.services)), "Campus & learning platform"),
        ]
        for index, (label, value, note) in enumerate(kpis):
            card = self._panel(cards, padding=(17, 15))
            card.grid(row=0, column=index, sticky="nsew", padx=(0 if index == 0 else 8, 0))
            cards.columnconfigure(index, weight=1, uniform="kpi")
            ttk.Label(card, text=self.tr(label), style="CardTitle.TLabel").pack(anchor=side)
            ttk.Label(card, text=value, style="KPI.TLabel").pack(anchor=side, pady=(7, 3))
            ttk.Label(card, text=self.tr(note), style="Muted.TLabel").pack(anchor=side)

        charts = ttk.Frame(self.page_area)
        charts.pack(fill="x", pady=(0, 16))
        service_panel = self._panel(charts, padding=18)
        service_panel.pack(side="right" if is_ar else "left", fill="both", expand=True, padx=(0, 8))
        self._subheading(service_panel, "Service satisfaction",
                         "Average rating from 1 to 5 · live from demo reviews")
        self._draw_service_bars(service_panel)

        sentiment_panel = self._panel(charts, padding=18)
        sentiment_panel.pack(side="left" if is_ar else "right", fill="both", expand=True, padx=(8, 0))
        self._subheading(sentiment_panel, "Sentiment breakdown", "Hybrid labels · model / fallback")
        self._draw_sentiment(sentiment_panel)

        issues_panel = self._panel(self.page_area, padding=18)
        issues_panel.pack(fill="both", expand=True)
        heading = ttk.Frame(issues_panel, style="FlatPanel.TFrame")
        heading.pack(fill="x", pady=(0, 12))
        left = ttk.Frame(heading, style="FlatPanel.TFrame")
        left.pack(side="right" if is_ar else "left")
        ttk.Label(left, text=self.tr("Recurring issues & improvement ideas"),
                  style="CardTitle.TLabel").pack(anchor=side)
        ttk.Label(left, text=self.tr("Predefined themes matched against anonymized review text."),
                  style="Muted.TLabel").pack(anchor=side, pady=(4, 0))
        if self.role == "Admin":
            ttk.Button(heading, text=self.tr("AI Suggestions"), style="Secondary.TButton",
                       command=self.generate_ai_suggestions).pack(side="left" if is_ar else "right", padx=6)
            ttk.Button(heading, text=self.tr("Export Summary"), style="Primary.TButton",
                       command=self.export_summary).pack(side="left" if is_ar else "right")
        tree_frame, tree = self._tree_with_scrollbar(
            issues_panel, columns=("issue", "count", "suggestion"), height=5
        )
        tree.heading("issue", text=self.tr("RECURRING ISSUE"), anchor=side)
        tree.heading("count", text=self.tr("MENTIONS"), anchor="center")
        tree.heading("suggestion", text=self.tr("PREDEFINED IMPROVEMENT SUGGESTION"), anchor=side)
        tree.column("issue", width=210, anchor=side)
        tree.column("count", width=100, anchor="center")
        tree.column("suggestion", width=570, anchor=side)
        for issue, keywords, suggestion in ISSUE_GUIDANCE:
            count = sum(
                1 for review in self.reviews
                if any(word in review["comment"].lower() for word in keywords)
            )
            if count:
                tree.insert("", "end", values=(self.tr(issue), count, self.tr(suggestion)))
        tree_frame.pack(fill="both", expand=True)

    def _draw_service_bars(self, parent: ttk.Frame) -> None:
        is_ar = self.language == "AR"
        shown = self.services
        canvas = tk.Canvas(parent, height=max(182, 16 + len(shown) * 28),
                           background=PANEL, highlightthickness=0)
        canvas.pack(fill="x", pady=(12, 0))
        if not shown:
            canvas.create_text(15, 30, text=self.tr("No services are configured"), anchor="w", fill=MUTED)
            return
        for row, service in enumerate(shown):
            y = 16 + row * 28
            ratings = [r["rating"] for r in self.reviews if r["service"] == service["name"]]
            avg = sum(ratings) / len(ratings) if ratings else 0
            label = self.service_label(service["name"])
            if is_ar:
                label_x, start_x, bar_width = 455, 165, 250
                canvas.create_text(label_x, y + 7, text=label, anchor="e", fill=INK, font=("Segoe UI", 9))
                canvas.create_rectangle(start_x, y, start_x + bar_width, y + 14, fill="#E2E8F0", outline="")
                if avg:
                    fill_w = bar_width * avg / 5
                    canvas.create_rectangle(start_x + bar_width - fill_w, y, start_x + bar_width,
                                            y + 14, fill=TEAL, outline="")
                canvas.create_text(start_x - 10, y + 7, text=f"{avg:.1f}" if ratings else "—",
                                   anchor="e", fill=MUTED, font=("Segoe UI Semibold", 9))
            else:
                start_x, bar_width = 175, 250
                canvas.create_text(0, y + 7, text=label, anchor="w", fill=INK, font=("Segoe UI", 9))
                canvas.create_rectangle(start_x, y, start_x + bar_width, y + 14, fill="#E2E8F0", outline="")
                if avg:
                    canvas.create_rectangle(start_x, y, start_x + bar_width * avg / 5,
                                            y + 14, fill=TEAL, outline="")
                canvas.create_text(start_x + bar_width + 12, y + 7, text=f"{avg:.1f}" if ratings else "—",
                                   anchor="w", fill=MUTED, font=("Segoe UI Semibold", 9))

    def _draw_sentiment(self, parent: ttk.Frame) -> None:
        is_ar = self.language == "AR"
        counts = {
            "Positive": sum(r["sentiment"] == "Positive" for r in self.reviews),
            "Neutral": sum(r["sentiment"] == "Neutral" for r in self.reviews),
            "Negative": sum(r["sentiment"] == "Negative" for r in self.reviews),
        }
        canvas = tk.Canvas(parent, height=190, background=PANEL, highlightthickness=0)
        canvas.pack(fill="x", pady=(6, 0))
        colors = {"Positive": TEAL, "Neutral": "#8AA0B6", "Negative": "#E47770"}
        total = sum(counts.values())
        donut_left = 265 if is_ar else 14
        donut_right = 411 if is_ar else 160
        donut_cx = (donut_left + donut_right) / 2
        if total:
            start = 90
            for label, count in counts.items():
                extent = 360 * count / total
                if extent:
                    canvas.create_arc(donut_left, 12, donut_right, 158, start=start, extent=extent,
                                     fill=colors[label], outline=PANEL, width=2)
                    start += extent
        else:
            canvas.create_oval(donut_left, 12, donut_right, 158, fill="#E2E8F0", outline="")
        canvas.create_text(donut_cx, 71, text=str(total), fill=INK, font=("Segoe UI Semibold", 20))
        canvas.create_text(donut_cx, 98, text=self.tr("reviews"), fill=MUTED, font=("Segoe UI", 9))

        for index, label in enumerate(("Positive", "Neutral", "Negative")):
            y = 35 + index * 36
            percent = round(counts[label] / total * 100) if total else 0
            if is_ar:
                canvas.create_oval(230, y, 242, y + 12, fill=colors[label], outline="")
                canvas.create_text(220, y + 6, text=self.tr(label), anchor="e", fill=INK, font=("Segoe UI", 10))
                canvas.create_text(10, y + 6, text=f"{counts[label]}  ·  {percent}%", anchor="w", fill=MUTED, font=("Segoe UI", 9))
            else:
                canvas.create_oval(195, y, 207, y + 12, fill=colors[label], outline="")
                canvas.create_text(217, y + 6, text=self.tr(label), anchor="w", fill=INK, font=("Segoe UI", 10))
                canvas.create_text(360, y + 6, text=f"{counts[label]}  ·  {percent}%", anchor="e", fill=MUTED, font=("Segoe UI", 9))

    def _render_reviews(self) -> None:
        side = "e" if self.language == "AR" else "w"
        panel = self._panel(self.page_area, padding=18)
        panel.pack(fill="both", expand=True)
        controls = ttk.Frame(panel, style="FlatPanel.TFrame")
        controls.pack(fill="x", pady=(0, 14))
        saved = self.page_state.get("Reviews", {})
        saved_service = saved.get("service", "All services")
        if saved_service != "All services" and self._find_service(saved_service) is None:
            saved_service = "All services"
        search_var = tk.StringVar(value=saved.get("search", ""))
        service_var = tk.StringVar(value=self.service_label(saved_service))
        sentiment_var = tk.StringVar(value=self.tr(saved.get("sentiment", "All sentiments")))
        availability_var = tk.StringVar(value=self.tr(saved.get("availability", "All release statuses")))

        ttk.Label(controls, text=self.tr("Search"), style="Muted.TLabel").grid(row=0, column=0, sticky=side)
        search = ttk.Entry(controls, textvariable=search_var, width=25)
        search.grid(row=1, column=0, padx=(0, 12), pady=(5, 0), sticky="ew")

        ttk.Label(controls, text=self.tr("SERVICE"), style="Muted.TLabel").grid(row=0, column=1, sticky=side)
        service_filter = ttk.Combobox(
            controls, textvariable=service_var,
            values=[self.tr("All services")] + [self.service_label(s["name"]) for s in self.services],
            state="readonly", width=21,
        )
        service_filter.grid(row=1, column=1, padx=(0, 12), pady=(5, 0))

        ttk.Label(controls, text=self.tr("SENTIMENT"), style="Muted.TLabel").grid(row=0, column=2, sticky=side)
        sentiment_filter = ttk.Combobox(
            controls, textvariable=sentiment_var,
            values=tuple(self.tr(label) for label in
                         ("All sentiments", "Positive", "Neutral", "Negative")),
            state="readonly", width=17,
        )
        sentiment_filter.grid(row=1, column=2, padx=(0, 12), pady=(5, 0))

        ttk.Label(controls, text=self.tr("Release status"), style="Muted.TLabel").grid(row=0, column=3, sticky=side)
        release_filter = ttk.Combobox(
            controls, textvariable=availability_var,
            values=tuple(self.tr(label) for label in
                         ("All release statuses", RELEASED_LABEL, LOCKED_LABEL, "Period ended", "Always open")),
            state="readonly", width=25,
        )
        release_filter.grid(row=1, column=3, pady=(5, 0))
        controls.columnconfigure(0, weight=1)
        self.review_filter_vars = {
            "search": search_var,
            "service": service_var,
            "sentiment": sentiment_var,
            "availability": availability_var,
        }

        columns = ("date", "service", "rating", "sentiment", "method", "availability", "comment")
        tree_frame, tree = self._tree_with_scrollbar(
            panel, columns=columns, height=12, selectmode="browse"
        )
        headings = {
            "date": "DATE", "service": "SERVICE", "rating": "RATING",
            "sentiment": "SENTIMENT", "method": "ANALYSIS METHOD",
            "availability": "RELEASE STATUS", "comment": "ANONYMIZED REVIEW",
        }
        widths = {"date": 85, "service": 145, "rating": 60, "sentiment": 90,
                  "method": 135, "availability": 180, "comment": 280}
        for col in columns:
            tree.heading(col, text=self.tr(headings[col]), anchor=side)
            tree.column(col, width=widths[col], anchor=side, stretch=(col == "comment"))
        tree_frame.pack(fill="both", expand=True)
        tree.tag_configure("odd", background=SOFT_PANEL)

        actions = ttk.Frame(panel, style="FlatPanel.TFrame")
        actions.pack(fill="x", pady=(13, 0))
        role_label = "Admin / Staff" if self.role == "Admin" else "Student"
        ttk.Label(
            actions, text=self.tr("Role: {role} · No student identifiers are stored.").format(
                role=self.tr(role_label)
            ),
            style="Muted.TLabel",
        ).pack(side="right" if self.language == "AR" else "left")
        if self.role == "Admin":
            ttk.Button(
                actions, text=self.tr("Delete Selected Review"), style="Danger.TButton",
                command=lambda: self._delete_selected_review(tree),
            ).pack(side="left" if self.language == "AR" else "right")

        def refresh(*args: Any) -> None:
            del args
            for item in tree.get_children():
                tree.delete(item)
            query = search_var.get().strip().lower()
            for index, review in enumerate(self.reviews):
                service = self._find_service(review["service"])
                if service is None:
                    continue
                status = self.tr(availability_label(service))
                if service_var.get() != self.tr("All services") and self.service_label(review["service"]) != service_var.get():
                    continue
                if sentiment_var.get() != self.tr("All sentiments") and self.tr(review["sentiment"]) != sentiment_var.get():
                    continue
                if availability_var.get() != self.tr("All release statuses") and status != availability_var.get():
                    continue
                searchable = " ".join(str(review[key]) for key in
                                      ("service", "sentiment", "method", "comment", "created")).lower()
                searchable += f" {self.service_label(review['service']).lower()} {self.tr(review['sentiment']).lower()}"
                if query and query not in searchable:
                    continue
                tree.insert("", "end", iid=str(index), values=(
                    review["created"], self.service_label(review["service"]), f'{review["rating"]} / 5',
                    self.tr(review["sentiment"]), self.tr(review["method"]), status, review["comment"],
                ), tags=("odd",) if index % 2 else ())

        search_var.trace_add("write", refresh)
        service_filter.bind("<<ComboboxSelected>>", refresh)
        sentiment_filter.bind("<<ComboboxSelected>>", refresh)
        release_filter.bind("<<ComboboxSelected>>", refresh)
        refresh()

    def _delete_selected_review(self, tree: ttk.Treeview) -> None:
        selection = tree.selection()
        if not selection:
            messagebox.showinfo(self.tr("Select a review"), self.tr("Choose a review row to delete."), parent=self)
            return
        index = int(selection[0])
        review = self.reviews[index]
        if messagebox.askyesno(
            self.tr("Delete review"),
            self.tr("Delete the selected review for {service}? This cannot be undone.").format(
                service=self.service_label(review["service"])),
            parent=self,
        ):
            review_id = review.get("id")
            if review_id is not None:
                logic.delete_review_as_admin(review_id, "admin")
            self._reload_data()
            self.show_page("Reviews")

    def start_rating(self, service_name: str) -> None:
        self.page_state["Add Review"] = {"service": service_name, "rating": "5", "comment": ""}
        self.show_page("Add Review")

    def _render_rate_list(self) -> None:
        is_ar = self.language == "AR"
        side = "e" if is_ar else "w"
        intro = self._panel(self.page_area, padding=20)
        intro.pack(fill="x", pady=(0, 10))
        ttk.Label(intro, text=self.tr("Available to Rate"), style="Title.TLabel").pack(anchor=side)
        ttk.Label(
            intro,
            text=self.tr("Choose an item below and tap Rate to share your anonymous feedback."),
            style="Muted.TLabel", wraplength=800,
        ).pack(anchor=side, pady=(5, 0))

        grid = ttk.Frame(self.page_area)
        grid.pack(fill="x")
        if not self.services:
            empty = self._panel(grid, padding=20)
            empty.pack(fill="x", pady=6)
            ttk.Label(empty, text=self.tr("No services are configured"),
                      style="Panel.TLabel").pack(anchor=side)
            return
        columns = 2
        for index, service in enumerate(self.services):
            column = index % columns
            grid.columnconfigure(column, weight=1, uniform="rate")
            card = self._panel(grid, padding=(20, 18))
            card.grid(row=index // columns, column=column, sticky="nsew", padx=6, pady=6)
            open_now = is_service_released(service)
            status = availability_label(service)
            ttk.Label(card, text=self.service_label(service["name"]), style="Panel.TLabel",
                      font=self.heading_font(13)).pack(anchor=side)
            tk.Label(
                card, text=self.tr(status),
                background=TEAL_PALE if open_now else "#E2E8F0",
                foreground=TEAL_DARK if open_now else MUTED,
                font=("Segoe UI", 9, "bold"), padx=10, pady=3,
            ).pack(anchor=side, pady=(8, 0))
            if not open_now:
                ttk.Label(card, text=self._service_unavailable_message(service),
                          style="Muted.TLabel", wraplength=330).pack(anchor=side, pady=(8, 0))
            ttk.Button(
                card,
                text=self.tr("Rate") if open_now else self.tr("Not available yet"),
                style="Primary.TButton" if open_now else "Secondary.TButton",
                state="normal" if open_now else "disabled",
                command=lambda name=service["name"]: self.start_rating(name),
            ).pack(anchor=side, pady=(14, 0))

    def _render_add_review(self) -> None:
        is_ar = self.language == "AR"
        side = "e" if is_ar else "w"
        justify = "right" if is_ar else "left"

        area = ttk.Frame(self.page_area)
        area.pack(fill="both", expand=True)
        left = self._panel(area, padding=22)
        left.pack(side="right" if is_ar else "left", fill="both", expand=True, padx=(0, 9))
        right = self._panel(area, padding=22)
        right.pack(side="left" if is_ar else "right", fill="both", expand=True, padx=(9, 0))

        saved = self.page_state.get("Add Review", {})
        ttk.Label(left, text=self.tr("Share anonymous feedback"), style="CardTitle.TLabel").pack(anchor=side)
        ttk.Label(
            left,
            text=self.tr("Help campus and teaching teams identify practical improvements. No student name or email is collected."),
            style="Muted.TLabel", wraplength=470,
        ).pack(anchor=side, pady=(5, 20))

        ttk.Label(left, text=self.tr("Campus service or learning item"), style="CardTitle.TLabel").pack(anchor=side)
        names = [self.service_label(service["name"]) for service in self.services]
        selected_name = saved.get("service", self.services[0]["name"] if self.services else "")
        if self._find_service(selected_name) is None:
            selected_name = self.services[0]["name"] if self.services else ""
        selected = tk.StringVar(value=self.service_label(selected_name) if selected_name else "")
        self.add_review_service_var = selected
        service_box = ttk.Combobox(
            left, textvariable=selected, values=names,
            state="readonly" if names else "disabled",
        )
        service_box.pack(fill="x", pady=(6, 16))

        status_box = ttk.Frame(left, style="FlatPanel.TFrame", padding=(13, 11))
        status_box.pack(fill="x", pady=(0, 17))
        status_title = ttk.Label(status_box, text="", style="CardTitle.TLabel")
        status_title.pack(anchor=side)
        status_message = ttk.Label(status_box, text="", style="Muted.TLabel",
                                   wraplength=460, justify=justify)
        status_message.pack(anchor=side, pady=(5, 0))

        ttk.Label(left, text=self.tr("Your rating"), style="CardTitle.TLabel").pack(anchor=side)
        rating_var = tk.StringVar(value=saved.get("rating", "5"))
        self.add_review_rating_var = rating_var
        rating_box = ttk.Combobox(left, textvariable=rating_var,
                                  values=("5", "4", "3", "2", "1"), state="readonly", width=12)
        rating_box.pack(anchor=side, pady=(6, 16))

        ttk.Label(left, text=self.tr("Feedback (optional)"), style="CardTitle.TLabel").pack(anchor=side)
        comment = tk.Text(left, height=6, wrap="word", relief="solid", bd=1,
                          font=("Segoe UI", 10), padx=9, pady=8,
                          highlightthickness=0, background="#FFFFFF", foreground=INK)
        comment.tag_configure("language_direction", justify=justify)
        comment.insert("1.0", saved.get("comment", ""))
        comment.tag_add("language_direction", "1.0", "end")
        comment.pack(fill="x", pady=(6, 5))
        self.add_review_comment = comment

        ttk.Label(
            left, text=self.tr("Please avoid names, email addresses, or details that identify a person."),
            style="Muted.TLabel", wraplength=470,
        ).pack(anchor=side, pady=(0, 15))

        button_row = ttk.Frame(left, style="FlatPanel.TFrame")
        button_row.pack(anchor=side)
        submit_button = ttk.Button(button_row, text=self.tr("Submit Anonymous Review"),
                                   style="Primary.TButton")
        submit_button.pack(side="right" if is_ar else "left")
        ttk.Button(
            button_row, text=self.tr("Back to list"), style="Secondary.TButton",
            command=lambda: self.show_page("Rate"),
        ).pack(side="right" if is_ar else "left", padx=(10 if is_ar else 10, 10 if is_ar else 0))

        def update_status(*args: Any) -> None:
            del args
            service = next(
                (item for item in self.services
                 if self.service_label(item["name"]) == selected.get()),
                None,
            )
            if service is None:
                status_title.configure(text=self.tr("No services are configured"))
                status_message.configure(text=self.tr("An administrator can add services before feedback is submitted."))
                rating_box.configure(state="disabled")
                submit_button.configure(state="disabled")
                return
            status = availability_label(service)
            status_title.configure(text=self.tr("Availability: {status}").format(status=self.tr(status)))
            if is_service_released(service):
                status_message.configure(text=self.tr("You can submit a rating for this service or learning item."))
                rating_box.configure(state="readonly")
                submit_button.configure(state="normal")
            else:
                status_message.configure(text=self._service_unavailable_message(service))
                rating_box.configure(state="disabled")
                submit_button.configure(state="disabled")

        def submit() -> None:
            service = next(
                (item for item in self.services
                 if self.service_label(item["name"]) == selected.get()),
                None,
            )
            if service is None:
                messagebox.showerror(
                    self.tr("Service unavailable"), self.tr("Select an available service."), parent=self
                )
                return
            if not is_service_released(service):
                messagebox.showwarning(
                    self.tr("Item not released"),
                    self._service_unavailable_message(service),
                    parent=self,
                )
                update_status()
                return
            try:
                rating = int(rating_var.get())
            except ValueError:
                messagebox.showerror(self.tr("Invalid rating"), self.tr("Choose a rating from 1 to 5."), parent=self)
                return
            if rating not in range(1, 6):
                messagebox.showerror(self.tr("Invalid rating"), self.tr("Choose a rating from 1 to 5."), parent=self)
                return
            text = comment.get("1.0", "end").strip()
            result = logic.add_review(self.current_user_id, service["id"], rating, text)
            if result != "OK":
                messagebox.showerror(self.tr("Review not saved"), result, parent=self)
                return
            self._reload_data()
            comment.delete("1.0", "end")
            self.page_state.pop("Add Review", None)
            messagebox.showinfo(
                self.tr("Review submitted"), self.tr("Your anonymous review has been added."), parent=self
            )
            self.show_page("Rate")

        submit_button.configure(command=submit)
        service_box.bind("<<ComboboxSelected>>", update_status)
        update_status()

        ttk.Label(right, text=self.tr("Privacy & analysis"), style="CardTitle.TLabel").pack(anchor=side)
        ttk.Label(
            right,
            text=self.tr("Reviews are stored in memory only for this demo. Sentiment is labeled Positive, Neutral, or Negative with an analysis-method label; no personal identifiers are requested."),
            style="Muted.TLabel", wraplength=465, justify=justify,
        ).pack(anchor=side, pady=(6, 0))

    def _render_services(self) -> None:
        if self.role != "Admin":
            return
        side = "e" if self.language == "AR" else "w"
        panel = self._panel(self.page_area, padding=20)
        panel.pack(fill="both", expand=True)
        saved = self.page_state.get("Services", {})
        ttk.Label(panel, text=self.tr("Manage campus and learning services"),
                  style="CardTitle.TLabel").pack(anchor=side)
        ttk.Label(
            panel,
            text=self.tr("Release controls apply to time-sensitive learning items. Locked items cannot receive new ratings."),
            style="Muted.TLabel", wraplength=800,
        ).pack(anchor=side, pady=(5, 18))
        cols = ("name", "type", "status", "period", "action")
        tree_frame, tree = self._tree_with_scrollbar(
            panel, columns=cols, height=8, selectmode="browse"
        )
        self.service_tree = tree
        for col, text, width in (
            ("name", "SERVICE / LEARNING ITEM", 245),
            ("type", "AVAILABILITY", 140),
            ("status", "RELEASE STATUS", 220),
            ("period", "AVAILABILITY PERIOD", 180),
            ("action", "ADMIN ACTION", 160),
        ):
            tree.heading(col, text=self.tr(text), anchor=side)
            tree.column(col, width=width, anchor=side)
        tree_frame.pack(fill="x", expand=False)

        def refresh() -> None:
            for item in tree.get_children():
                tree.delete(item)
            for index, service in enumerate(self.services):
                if service["time_gated"]:
                    action = "Set to Locked" if service["released"] else "Set to Released"
                    kind = "Release-gated"
                else:
                    action = "Always open"
                    kind = "Standard service"
                period = (
                    f"{service['available_from']} – {service['available_until']}"
                    if service.get("available_from") and service.get("available_until")
                    else self.tr("No date limit")
                )
                tree.insert("", "end", iid=str(index), values=(
                    self.service_label(service["name"]), self.tr(kind),
                    self.tr(availability_label(service)), period, self.tr(action),
                ))
            selected_name = saved.get("selected", "")
            selected_index = next(
                (index for index, service in enumerate(self.services)
                 if service["name"] == selected_name),
                None,
            )
            if selected_index is not None:
                tree.selection_set(str(selected_index))

        def toggle_selected() -> None:
            selection = tree.selection()
            if not selection:
                messagebox.showinfo(
                    self.tr("Select a service"), self.tr("Choose a release-gated item first."), parent=self
                )
                return
            service = self.services[int(selection[0])]
            if not service["time_gated"]:
                messagebox.showinfo(
                    self.tr("Not release-gated"),
                    self.tr("This service is always open and does not have a release control."),
                    parent=self,
                )
                return
            service["released"] = not service["released"]
            database.update_service_release(service["id"], service["released"])
            refresh()
            tree.selection_set(str(self.services.index(service)))

        refresh()
        actions = ttk.Frame(panel, style="FlatPanel.TFrame")
        actions.pack(fill="x", pady=(12, 20))
        ttk.Button(actions, text=self.tr("Toggle Selected Release"), style="Primary.TButton",
                   command=toggle_selected).pack(side="right" if self.language == "AR" else "left")
        ttk.Label(actions, text=self.tr("Status changes take effect immediately in review forms and filters."),
                  style="Muted.TLabel").pack(side="right" if self.language == "AR" else "left", padx=12)

        form = ttk.LabelFrame(panel, text=self.tr("Add a service or learning item"), padding=(14, 12))
        form.pack(fill="x", pady=(0, 14))
        name_var = tk.StringVar(value=saved.get("name", ""))
        self.service_name_var = name_var
        gated_var = tk.BooleanVar(value=saved.get("gated", False))
        self.service_gated_var = gated_var
        initial_released_var = tk.BooleanVar(value=saved.get("released", False))
        self.service_released_var = initial_released_var
        available_from_var = tk.StringVar(value=saved.get("available_from", ""))
        available_until_var = tk.StringVar(value=saved.get("available_until", ""))
        self.service_available_from_var = available_from_var
        self.service_available_until_var = available_until_var

        ttk.Label(form, text=self.tr("Name"), style="Panel.TLabel").grid(
            row=0, column=0, sticky=side, padx=(0, 12)
        )
        ttk.Label(form, text=self.tr("Active from (YYYY-MM-DD)"), style="Panel.TLabel").grid(
            row=0, column=1, sticky=side, padx=(0, 12)
        )
        ttk.Label(form, text=self.tr("Active through (YYYY-MM-DD)"), style="Panel.TLabel").grid(
            row=0, column=2, sticky=side
        )
        ttk.Entry(form, textvariable=name_var, width=34).grid(
            row=1, column=0, sticky="ew", padx=(0, 12), pady=(5, 10)
        )
        available_from_entry = ttk.Entry(form, textvariable=available_from_var, width=18)
        available_from_entry.grid(row=1, column=1, sticky="ew", padx=(0, 12), pady=(5, 10))
        available_until_entry = ttk.Entry(form, textvariable=available_until_var, width=18)
        available_until_entry.grid(row=1, column=2, sticky="ew", pady=(5, 10))

        def update_date_fields() -> None:
            state = "normal" if gated_var.get() else "disabled"
            available_from_entry.configure(state=state)
            available_until_entry.configure(state=state)
            if not gated_var.get():
                available_from_var.set("")
                available_until_var.set("")

        ttk.Checkbutton(
            form, text=self.tr("Release-gated learning item"),
            variable=gated_var, command=update_date_fields,
        ).grid(row=2, column=0, sticky=side, pady=(0, 6))
        ttk.Checkbutton(form, text=self.tr("Released / Active"), variable=initial_released_var).grid(
            row=2, column=1, sticky=side, pady=(0, 6)
        )
        ttk.Label(form, text=self.tr("Use YYYY-MM-DD for both dates."),
                  style="Muted.TLabel").grid(row=3, column=0, columnspan=2, sticky=side)
        update_date_fields()

        def add_service() -> None:
            name = name_var.get().strip()
            if not name:
                messagebox.showerror(
                    self.tr("Name required"), self.tr("Enter a service or learning item name."), parent=self
                )
                return
            if any(service["name"].casefold() == name.casefold() for service in self.services):
                messagebox.showerror(
                    self.tr("Already exists"), self.tr("That service is already in the list."), parent=self
                )
                return
            gated = gated_var.get()
            start_text = available_from_var.get().strip()
            end_text = available_until_var.get().strip()
            start_date: date | None = None
            end_date: date | None = None
            if gated and bool(start_text) != bool(end_text):
                messagebox.showerror(
                    self.tr("Invalid availability period"),
                    self.tr("Enter both dates or leave both blank."),
                    parent=self,
                )
                return
            if gated and start_text and end_text:
                if any(
                    re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) is None
                    for value in (start_text, end_text)
                ):
                    messagebox.showerror(
                        self.tr("Invalid availability period"),
                        self.tr("Use YYYY-MM-DD for both dates."),
                        parent=self,
                    )
                    return
                try:
                    start_date = datetime.strptime(start_text, "%Y-%m-%d").date()
                    end_date = datetime.strptime(end_text, "%Y-%m-%d").date()
                except ValueError:
                    messagebox.showerror(
                        self.tr("Invalid availability period"),
                        self.tr("Use YYYY-MM-DD for both dates."),
                        parent=self,
                    )
                    return
                if start_date > end_date:
                    messagebox.showerror(
                        self.tr("Invalid availability period"),
                        self.tr("The start date must be on or before the end date."),
                        parent=self,
                    )
                    return
            try:
                database.add_service_full(
                    name, name, True, gated, initial_released_var.get() if gated else True,
                    start_date.isoformat() if start_date else None,
                    end_date.isoformat() if end_date else None,
                )
            except Exception as error:
                messagebox.showerror(self.tr("Add Service"), str(error), parent=self)
                return
            self._reload_data()
            name_var.set("")
            gated_var.set(False)
            initial_released_var.set(False)
            available_from_var.set("")
            available_until_var.set("")
            update_date_fields()
            refresh()

        ttk.Button(form, text=self.tr("Add Service"), style="Secondary.TButton",
                   command=add_service).grid(row=2, column=2, sticky="e", pady=(0, 6))
        form.columnconfigure(0, weight=2)
        form.columnconfigure(1, weight=1)
        form.columnconfigure(2, weight=1)

        ttk.Button(panel, text=self.tr("Remove Selected Service"), style="Danger.TButton",
                   command=lambda: self._remove_service(tree)).pack(anchor=side)
        ttk.Label(
            panel,
            text=self.tr("Removing a service also removes its associated demo reviews. Service availability is visible to all roles."),
            style="Muted.TLabel", wraplength=850,
        ).pack(anchor=side, pady=(12, 0))

    def _remove_service(self, tree: ttk.Treeview) -> None:
        selection = tree.selection()
        if not selection:
            messagebox.showinfo(
                self.tr("Select a service"), self.tr("Choose a service row to remove."), parent=self
            )
            return
        service = self.services[int(selection[0])]
        if not messagebox.askyesno(
            self.tr("Remove service"),
            self.tr("Remove {service} and its associated demo reviews?").format(
                service=self.service_label(service["name"])),
            parent=self,
        ):
            return
        self._capture_page_state()
        name = service["name"]
        database.delete_service(service["id"])
        self._reload_data()
        tree.selection_remove(tree.selection())
        self.page_state["Services"]["selected"] = ""
        self.show_page("Services")

    def generate_ai_suggestions(self) -> None:
        try:
            self._reload_data()
            results = logic.get_report()
        except Exception as error:
            messagebox.showerror(self.tr("AI Suggestions"), str(error), parent=self)
            return
        if not results:
            messagebox.showinfo(self.tr("AI Suggestions"),
                                self.tr("No unresolved complaints or negative reviews to analyze."),
                                parent=self)
            return
        names = {service["id"]: service["name"] for service in self.services}
        lines = []
        for service_id, count, suggestion in results:
            lines.append(f"{names.get(service_id, 'Service')} ({count}):\n{suggestion}")
        messagebox.showinfo(self.tr("AI Suggestions"), "\n\n".join(lines), parent=self)

    def export_summary(self) -> None:
        if self.role != "Admin":
            messagebox.showerror(
                self.tr("Admin / Staff only"),
                self.tr("Only Admin / Staff can view reports and export summaries."),
                parent=self,
            )
            return
        self._reload_data()
        path = filedialog.asksaveasfilename(
            parent=self,
            title=self.tr("Export anonymized Reviews Analyzer summary"),
            defaultextension=".csv",
            initialfile=self.tr("reviews_analyzer_summary.csv"),
            filetypes=((self.tr("CSV files"), "*.csv"),),
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as csv_file:
                writer = csv.writer(csv_file)
                writer.writerow(("section", "item", "value", "details"))
                total = len(self.reviews)
                average = sum(r["rating"] for r in self.reviews) / total if total else 0
                writer.writerow(("overview", "total_reviews", total, "Anonymized demo feedback"))
                writer.writerow(("overview", "average_rating", f"{average:.2f}", "Scale: 1 to 5"))
                for label in ("Positive", "Neutral", "Negative"):
                    count = sum(r["sentiment"] == label for r in self.reviews)
                    writer.writerow(("sentiment", label, count, "Hybrid sentiment label"))
                for service in self.services:
                    reviews = [r for r in self.reviews if r["service"] == service["name"]]
                    service_average = (
                        f'{sum(r["rating"] for r in reviews) / len(reviews):.2f}'
                        if reviews else ""
                    )
                    period = (
                        f'{service["available_from"]}–{service["available_until"]}'
                        if service.get("available_from") and service.get("available_until")
                        else "No date limit"
                    )
                    writer.writerow((
                        "service", service["name"], service_average,
                        f"{len(reviews)} review(s); {availability_label(service)}; {period}",
                    ))
                for issue, keywords, suggestion in ISSUE_GUIDANCE:
                    count = sum(
                        1 for review in self.reviews
                        if any(word in review["comment"].lower() for word in keywords)
                    )
                    if count:
                        writer.writerow(("recurring_issue", issue, count, suggestion))
        except OSError as error:
            messagebox.showerror(
                self.tr("Export failed"),
                self.tr("Could not write the CSV file:\n{error}").format(error=error),
                parent=self,
            )
            return
        messagebox.showinfo(
            self.tr("Export complete"), self.tr("Anonymized summary exported as CSV."), parent=self
        )

    def _find_service(self, name: str) -> dict[str, Any] | None:
        return next((service for service in self.services if service["name"] == name), None)


if __name__ == "__main__":
    ReviewsAnalyzerApp().mainloop()
