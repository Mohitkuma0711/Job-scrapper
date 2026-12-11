#!/usr/bin/env python3
import asyncio
import json

from backend.database import connect_to_database, close_database_connection


async def main():
    db = await connect_to_database()
    apps = await db.applications.find().sort("appliedAt", -1).to_list(50)
    if not apps:
        print("No applications found.")
    for app in apps:
        # SupabaseCollection flattens JSONB data keys onto the top-level document dict.
        resume = app.get("resume") if isinstance(app.get("resume"), dict) else {}
        resume_fields = [
            resume.get("storagePath"),
            app.get("resumePath"),
            app.get("filePath"),
            app.get("resume_url"),
            app.get("url"),
        ]
        resume_ref = next((r for r in resume_fields if r), None)
        print(json.dumps({
            "id": app.get("_id"),
            "userId": app.get("userId"),
            "jobLink": app.get("jobLink"),
            "appliedAt": app.get("appliedAt"),
            "resume_ref": resume_ref,
        }, indent=2, ensure_ascii=False, default=str))
        print("-" * 40)

    await close_database_connection()


if __name__ == "__main__":
    asyncio.run(main())
