import argparse
from uuid import UUID
from fastapi import HTTPException
from app.core.database import SessionLocal
from app.journey.preview import advance_preview


def main():
    parser = argparse.ArgumentParser(description='Advance one specific development enquiry using its scheduled simulation clock. Stop the normal worker first.')
    parser.add_argument('--enquiry-id', required=True, type=UUID)
    parser.add_argument('--day', required=True, type=int, choices=[1, 2, 3, 4])
    parser.add_argument('--confirm-simulation', action='store_true', required=True)
    args = parser.parse_args()
    with SessionLocal() as db:
        try:
            result = advance_preview(db, args.enquiry_id, args.day)
        except HTTPException as exc:
            parser.error(str(exc.detail))
    print(f"Simulation day {args.day} processed. Plan status: {result['status']}. {result['message']}")

if __name__ == '__main__':
    main()
