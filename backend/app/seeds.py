from datetime import datetime, timezone, timedelta
from uuid import uuid4

def seed_memory_data(memory_users: dict, memory_reports: dict, hash_password_func):
    now = datetime.now(timezone.utc)
    
    # 1. Administrator Account (matches README.md)
    admin_id = str(uuid4())
    memory_users["admin@cleanbengaluru.in"] = {
        "id": admin_id,
        "full_name": "Ward Operations Admin",
        "email": "admin@cleanbengaluru.in",
        "phone": "+91 80 2266 0000",
        "password_hash": hash_password_func("Admin@CleanBlr2026"),
        "role": "admin",
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    }

    # 2. Candidate Residents (matches README.md and seed dataset)
    candidate_defs = [
        {"name": "Saksham Kulkarni", "email": "saksham@example.com", "phone": "+91 98765 54421", "password": "StrongPassword123!"},
        {"name": "Rishikesh V Reddy", "email": "rishikesh.reddy@example.com", "phone": "+91 91876 54008", "password": "Resident@CleanBlr2026"},
        {"name": "N Shreyas Adithya", "email": "shreyas.adithya@example.com", "phone": "+91 90123 45572", "password": "Resident@CleanBlr2026"},
        {"name": "Ananya Rao", "email": "ananya.rao@example.com", "phone": "+91 98450 12345", "password": "Resident@CleanBlr2026"},
        {"name": "Deepak Sundaram", "email": "deepak.sundaram@example.com", "phone": "+91 97401 98765", "password": "Resident@CleanBlr2026"},
        {"name": "Pooja Hegde", "email": "pooja.hegde@example.com", "phone": "+91 99002 33445", "password": "Resident@CleanBlr2026"},
        {"name": "Arjun Nair", "email": "arjun.nair@example.com", "phone": "+91 96118 77654", "password": "Resident@CleanBlr2026"},
        {"name": "Kavitha Murthy", "email": "kavitha.murthy@example.com", "phone": "+91 94480 88990", "password": "Resident@CleanBlr2026"},
        {"name": "Siddharth Rao", "email": "siddharth.rao@example.com", "phone": "+91 98860 11223", "password": "Resident@CleanBlr2026"},
    ]

    candidate_users = []
    for c in candidate_defs:
        uid = str(uuid4())
        u = {
            "id": uid,
            "full_name": c["name"],
            "email": c["email"],
            "phone": c["phone"],
            "password_hash": hash_password_func(c["password"]),
            "role": "user",
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
        memory_users[c["email"]] = u
        candidate_users.append(u)

    # 3. Reports & Lifecycle Events
    report_defs = [
        {
            "case_id": "CB-2026-01482",
            "candidate_idx": 0,
            "source": "citizen",
            "category": "roadside_garbage",
            "description": "Continuous accumulation of black garbage bags along the pedestrian sidewalk near the corner tree.",
            "location": "8th Main, Koramangala 4th Block",
            "lat": 12.9352, "lng": 77.6245,
            "density_score": 41,
            "severity": "moderate",
            "status": "assigned",
            "evidence_url": "/uploads/cb_2026_01482_evidence.jpg",
            "minutes_ago": 25,
            "events": [
                ("submitted", "Resident report submitted with photo evidence", 25),
                ("assigned", "Assigned to Ward 151 health inspector team for morning clearance", 15)
            ]
        },
        {
            "case_id": "CB-2026-01477",
            "candidate_idx": None,
            "source": "bus_camera",
            "category": "illegal_dumping",
            "description": "Automated vision trigger: large debris pile discarded near service road stormwater drain.",
            "location": "Outer Ring Road, Bellandur Service Road",
            "lat": 12.9304, "lng": 77.6784,
            "density_score": 68,
            "severity": "high",
            "status": "submitted",
            "evidence_url": "/uploads/cb_2026_01477_evidence.jpg",
            "minutes_ago": 45,
            "events": [
                ("submitted", "Bus-camera vision trigger received from Route 500D (confidence 92%)", 45)
            ]
        },
        {
            "case_id": "CB-2026-01465",
            "candidate_idx": 2,
            "source": "citizen",
            "category": "overflowing_bin",
            "description": "Community bin overflowing onto roadway causing foul smell and stray cattle gathering.",
            "location": "Hosur Road Underpass, Adugodi",
            "lat": 12.9417, "lng": 77.6101,
            "density_score": 82,
            "severity": "critical",
            "status": "in_progress",
            "evidence_url": "/uploads/cb_2026_01465_evidence.jpg",
            "minutes_ago": 90,
            "events": [
                ("submitted", "Resident report submitted with photo evidence", 90),
                ("assigned", "Ward supervisor notified for emergency compactor dispatch", 75),
                ("in_progress", "Compactor truck KA-01-EA-4921 deployed to site", 30)
            ]
        },
        {
            "case_id": "CB-2026-01490",
            "candidate_idx": 3,
            "source": "citizen",
            "category": "construction_waste",
            "description": "Cement bags and plaster debris dumped on footpath blocking elderly pedestrian access.",
            "location": "100 Feet Road, Indiranagar",
            "lat": 12.9719, "lng": 77.6412,
            "density_score": 55,
            "severity": "moderate",
            "status": "assigned",
            "evidence_url": "/uploads/cb_2026_01490_evidence.jpg",
            "minutes_ago": 120,
            "events": [
                ("submitted", "Resident report submitted", 120),
                ("assigned", "Routed to East Zone civil works enforcement squad", 60)
            ]
        },
        {
            "case_id": "CB-2026-01495",
            "candidate_idx": 4,
            "source": "citizen",
            "category": "roadside_garbage",
            "description": "Piles of mixed municipal solid waste scattered after overnight storm near park gate.",
            "location": "27th Main, HSR Layout Sector 2",
            "lat": 12.9116, "lng": 77.6533,
            "density_score": 74,
            "severity": "high",
            "status": "in_progress",
            "evidence_url": "/uploads/cb_2026_01495_evidence.jpg",
            "minutes_ago": 180,
            "events": [
                ("submitted", "Resident report submitted", 180),
                ("assigned", "Assigned to HSR Sector 2 pourakarmika marshals", 140),
                ("in_progress", "Morning cleanup beat team on site with mini-tipper", 40)
            ]
        },
        {
            "case_id": "CB-2026-01502",
            "candidate_idx": 5,
            "source": "citizen",
            "category": "overflowing_bin",
            "description": "Commercial market wet waste bin overflowing onto vendor lane causing severe health hazard.",
            "location": "8th Cross, Malleshwaram Market",
            "lat": 13.0031, "lng": 77.5694,
            "density_score": 88,
            "severity": "critical",
            "status": "submitted",
            "evidence_url": "/uploads/cb_2026_01502_evidence.jpg",
            "minutes_ago": 50,
            "events": [
                ("submitted", "High-priority commercial zone report received", 50)
            ]
        },
        {
            "case_id": "CB-CAM-2026-00314",
            "candidate_idx": None,
            "source": "bus_camera",
            "category": "illegal_dumping",
            "description": "Bus camera route 335E flagged construction slag dumped opposite tech park entrance.",
            "location": "ITPL Main Road, Whitefield",
            "lat": 12.9856, "lng": 77.7289,
            "density_score": 79,
            "severity": "high",
            "status": "assigned",
            "evidence_url": "/uploads/cb_cam_2026_00314_evidence.jpg",
            "minutes_ago": 210,
            "events": [
                ("submitted", "Camera telemetry from BMTC route 335E recorded", 210),
                ("assigned", "Forwarded to Mahadevapura ward sanitary inspector", 110)
            ]
        },
        {
            "case_id": "CB-2026-01518",
            "candidate_idx": 6,
            "source": "citizen",
            "category": "roadside_garbage",
            "description": "Dry leaves and discarded packaging piled up near public library compound wall.",
            "location": "11th Main, Jayanagar 4th Block",
            "lat": 12.9250, "lng": 77.5838,
            "density_score": 38,
            "severity": "moderate",
            "status": "resolved",
            "evidence_url": "/uploads/cb_2026_01518_evidence.jpg",
            "minutes_ago": 360,
            "events": [
                ("submitted", "Resident report received", 360),
                ("assigned", "Assigned to South Zone Ward 168 team", 300),
                ("in_progress", "Sweeping and segregated collection started", 180),
                ("resolved", "Footpath fully cleared and sanitized", 60)
            ]
        },
        {
            "case_id": "CB-2026-01524",
            "candidate_idx": 7,
            "source": "citizen",
            "category": "construction_waste",
            "description": "Unattended road cutting debris left on roadside following cable trenching works.",
            "location": "Kaikondrahalli, Sarjapur Road",
            "lat": 12.9145, "lng": 77.6811,
            "density_score": 62,
            "severity": "high",
            "status": "assigned",
            "evidence_url": "/uploads/cb_2026_01524_evidence.jpg",
            "minutes_ago": 150,
            "events": [
                ("submitted", "Resident complaint submitted with geolocated photo", 150),
                ("assigned", "Issued notice to road infrastructure maintenance contractor", 95)
            ]
        },
        {
            "case_id": "CB-2026-01530",
            "candidate_idx": 8,
            "source": "citizen",
            "category": "overflowing_bin",
            "description": "Public park perimeter dustbin overflowing with plastic beverage cups and food containers.",
            "location": "BTM Layout 2nd Stage, Outer Ring Road Junction",
            "lat": 12.9166, "lng": 77.6101,
            "density_score": 71,
            "severity": "high",
            "status": "submitted",
            "evidence_url": "/uploads/cb_2026_01530_evidence.jpg",
            "minutes_ago": 35,
            "events": [
                ("submitted", "Resident report received", 35)
            ]
        }
    ]

    for rep in report_defs:
        rep_id = str(uuid4())
        user = candidate_users[rep["candidate_idx"]] if rep["candidate_idx"] is not None else None
        created_time = now - timedelta(minutes=rep["minutes_ago"])
        
        events = []
        prev_st = None
        for ev_status, ev_note, ev_mins in rep["events"]:
            events.append({
                "previous_status": prev_st,
                "new_status": ev_status,
                "note": ev_note,
                "created_at": now - timedelta(minutes=ev_mins)
            })
            prev_st = ev_status

        memory_reports[rep["case_id"]] = {
            "id": rep_id,
            "case_id": rep["case_id"],
            "user_id": user["id"] if user else None,
            "source": rep["source"],
            "category": rep["category"],
            "description": rep["description"],
            "location_label": rep["location"],
            "latitude": rep["lat"],
            "longitude": rep["lng"],
            "evidence_url": rep["evidence_url"],
            "density_score": rep["density_score"],
            "severity": rep["severity"],
            "ai_status": "completed",
            "ai_model_id": "roadside_garbage_yolov8n",
            "ai_detection_count": max(1, int(round((rep["density_score"] or 40) / 10))),
            "ai_detections_json": None,
            "ai_error_message": None,
            "ai_processed_at": created_time,
            "status": rep["status"],
            "created_at": created_time,
            "updated_at": now,
            "sender_name": user["full_name"] if user else f"Camera Route {rep['case_id'][-5:]}",
            "sender_email": user["email"] if user else None,
            "events": events
        }
