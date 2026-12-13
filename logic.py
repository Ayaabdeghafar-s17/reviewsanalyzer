
import hashlib
import hmac
import re
import secrets

import database

def hash_password(password):
    salt = secrets.token_bytes(16)
    hash_bytes = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310_000)
    return salt.hex() + "$" + hash_bytes.hex()


def verify_password(password, stored):
    if stored is None or "$" not in stored:
        return False
    salt_hex, hash_hex = stored.split("$")
    salt = bytes.fromhex(salt_hex)
    new_hash = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310_000)
    return hmac.compare_digest(new_hash.hex(), hash_hex)

NATIONAL_ID_PATTERN = r"30[0-9]{12}"


def create_student_account(ssn, email, password, confirm):
    if re.fullmatch(NATIONAL_ID_PATTERN, ssn) is None:
        return "الرقم القومي لازم 14 رقم ويبدأ بـ 30"
    if "@" not in email or "." not in email.split("@")[-1]:
        return "الإيميل غير صحيح"
    if len(password) < 6:
        return "الباسورد لازم يكون 6 حروف على الأقل"
    if password != confirm:
        return "الباسورد وتأكيده مش متطابقين"

    student = database.check_student(ssn)
    if student is None:
        return "الرقم القومي غير مسجل في كشف الطلبة"
    if student["password_hash"] is not None:
        return "الحساب موجود قبل كده، سجّلي دخول"

    done = database.create_student_password(ssn, email, hash_password(password))
    if done:
        return "OK"
    return "الإيميل مش مطابق للمسجل عند شؤون الطلبة"


def login_student(ssn, password):
    student = database.check_student(ssn)
    if student is None:
        return None
    if not verify_password(password, student["password_hash"]):
        return None
    return {"user_id": student["user_id"], "name": student["name"], "role": "student"}


def login_admin(email, password):
    admin = database.get_user_by_email(email, "admin")
    if admin is None:
        return None
    if not verify_password(password, admin["password_hash"]):
        return None
    return {"user_id": admin["user_id"], "name": admin["name"], "role": "admin"}

def get_services():
    services = []
    for s in database.select_service(active_only=True):
        services.append({"id": s["service_id"], "name": s["service_name"]})
    return services


def validate_review(service_id, rating, text):
    if service_id is None:
        return "اختاري الخدمة"
    if not isinstance(rating, int) or rating < 1 or rating > 5:
        return "التقييم لازم يكون رقم من 1 لـ 5"
    if len(text) > 200:
        return "الملاحظة طويلة، الحد الأقصى 200 حرف"
    return "OK"


def add_review(user_id, service_id, rating, text=""):
    result = validate_review(service_id, rating, text)
    if result != "OK":
        return result
    database.submit_review(user_id, service_id, rating, text.strip())
    return "OK"


def delete_my_review(review_id, user_id):
    return database.delete_review(review_id, user_id)

def validate_problem(service_id, description):
    if service_id is None:
        return "اختاري الخدمة"
    if description.strip() == "":
        return "اكتبي وصف المشكلة"
    if len(description) > 200:
        return "الوصف طويل، الحد الأقصى 200 حرف"
    return "OK"


def add_problem(user_id, service_id, description):
    result = validate_problem(service_id, description)
    if result != "OK":
        return result
    database.insert_problem(user_id, service_id, description.strip())
    return "OK"


def change_problem_status(problem_id, new_status, role):
    if role != "admin":
        return "غير مسموح"
    if new_status not in ["pending", "in progress", "solved"]:
        return "حالة غير صحيحة"
    if database.update_problem_status(problem_id, new_status):
        return "OK"
    return "المشكلة مش موجودة"


def get_reviews():
    reviews = []
    for r in database.select_reviews():
        reviews.append({
            "id": r["review_id"],
            "user_id": r["user_id"],
            "service_id": r["service_id"],
            "text": r["feedback"],
            "rating": r["rating"],
            "sentiment": r["sentiment"],
            "date": r["created_at"],
        })
    return reviews


def get_problems():
    problems = []
    for p in database.select_problem():
        problems.append({
            "id": p["problem_id"],
            "user_id": p["user_id"],
            "service_id": p["service_id"],
            "text": p["description"],
            "status": p["status"],
            "date": p["created_at"],
        })
    return problems


def get_average(service_id):
    ratings = []
    for r in get_reviews():
        if r["service_id"] == service_id:
            ratings.append(r["rating"])
    if len(ratings) == 0:
        return 0
    return round(sum(ratings) / len(ratings), 1)


def get_sentiment_counts():
    counts = {"positive": 0, "neutral": 0, "negative": 0}
    for r in get_reviews():
        if r["sentiment"] in counts:
            counts[r["sentiment"]] += 1
    return counts


def get_all_services():
    services = []
    for s in database.select_service():
        services.append({
            "id": s["service_id"],
            "name": s["service_name"],
            "description": s["description"],
            "active": s["is_active"] == 1,
        })
    return services


def add_service(name, description, is_active, role):
    if role != "admin":
        return "غير مسموح"
    name = name.strip()
    if name == "":
        return "اكتبي اسم الخدمة"
    for s in get_all_services():
        if s["name"].lower() == name.lower():
            return "الخدمة دي موجودة قبل كده"
    if description.strip() == "":
        description = name          
    flag = 1 if is_active else 0
    database.insert_services([(name, description.strip(), flag)])
    return "OK"


def set_service_active(service_id, is_active, role):
    if role != "admin":
        return "غير مسموح"
    flag = 1 if is_active else 0
    if database.update_service_status(service_id, flag):
        return "OK"
    return "الخدمة مش موجودة"


def remove_service(service_id, role):
    if role != "admin":
        return "غير مسموح"
    for r in get_reviews():
        if r["service_id"] == service_id:
            return "الخدمة عليها تقييمات، اقفليها بدل ما تمسحيها"
    for p in get_problems():
        if p["service_id"] == service_id:
            return "الخدمة عليها مشاكل، اقفليها بدل ما تمسحيها"
    if database.delete_service(service_id):
        return "OK"
    return "الخدمة مش موجودة"

def delete_review_as_admin(review_id, role):
    if role != "admin":
        return "غير مسموح"
    for r in get_reviews():
        if r["id"] == review_id:
            database.delete_review(review_id, r["user_id"])
            return "OK"
    return "التقييم مش موجود"


def filter_reviews(search="", service_id=None, sentiment=None, service_active=None):
    active_by_id = {}
    for s in get_all_services():
        active_by_id[s["id"]] = s["active"]

    result = []
    for r in get_reviews():
        if service_id is not None and r["service_id"] != service_id:
            continue
        if sentiment is not None and r["sentiment"] != sentiment:
            continue
        if service_active is not None and active_by_id.get(r["service_id"]) != service_active:
            continue
        if search.strip() != "":
            text = r["text"] or ""
            if search.strip().lower() not in text.lower():
                continue
        result.append(r)
    return result


def get_dashboard_stats():
    reviews = get_reviews()
    total = len(reviews)
    sentiment = get_sentiment_counts()

    ratings = []
    for r in reviews:
        ratings.append(r["rating"])

    average = 0
    positive_percent = 0
    if total > 0:
        average = round(sum(ratings) / total, 1)
        positive_percent = round(sentiment["positive"] / total * 100)

    service_averages = []
    for s in get_all_services():
        count = 0
        for r in reviews:
            if r["service_id"] == s["id"]:
                count += 1
        service_averages.append({
            "id": s["id"],
            "name": s["name"],
            "average": get_average(s["id"]),
            "count": count,
            "active": s["active"],
        })

    return {
        "total": total,
        "average": average,
        "positive_percent": positive_percent,
        "services_count": len(service_averages),
        "sentiment": sentiment,
        "service_averages": service_averages,
    }


def get_export_rows():
    stats = get_dashboard_stats()
    rows = [("section", "item", "value", "details")]
    rows.append(("overview", "total_reviews", stats["total"], ""))
    rows.append(("overview", "average_rating", stats["average"], "Scale: 1 to 5"))
    for label in ["positive", "neutral", "negative"]:
        rows.append(("sentiment", label, stats["sentiment"][label], ""))
    for s in stats["service_averages"]:
        status = "Active" if s["active"] else "Locked"
        rows.append(("service", s["name"], s["average"], str(s["count"]) + " review(s); " + status))
    return rows

def get_report():
    import ai_analysis
    return ai_analysis.analyze(get_problems(), get_reviews())