import json
import boto3
from datetime import datetime

s3 = boto3.client("s3")
rekognition = boto3.client("rekognition", region_name="us-east-1")
dynamodb = boto3.resource("dynamodb", region_name="us-east-1")

EMPLOYEE_TABLE = dynamodb.Table("employee")
ATTENDANCE_TABLE = dynamodb.Table("attendance")   # 👈 new table for attendance logs
FEEDBACK_BUCKET = "visitor-feedback-bucket"

def lambda_handler(event, context):
    try:
        source_bucket = event["Records"][0]["s3"]["bucket"]["name"]
        object_key = event["Records"][0]["s3"]["object"]["key"]

        # Get image bytes
        image_bytes = s3.get_object(Bucket=source_bucket, Key=object_key)['Body'].read()

        # Search face in Rekognition collection
        response = rekognition.search_faces_by_image(
            CollectionId="employees",
            Image={"Bytes": image_bytes},
            MaxFaces=1,
            FaceMatchThreshold=90
        )

        # Default values
        employee_name = "Unknown visitor"
        faceId = None

        if len(response["FaceMatches"]) > 0:
            faceId = response["FaceMatches"][0]["Face"]["FaceId"]
            emp = EMPLOYEE_TABLE.get_item(Key={"rekognitionId": faceId})
            if "Item" in emp:
                employee_name = f"{emp['Item']['firstName']} {emp['Item']['lastName']}"

        # Create timestamp
        timestamp = datetime.utcnow().isoformat()

        # Log attendance in DynamoDB
        ATTENDANCE_TABLE.put_item(
            Item={
                "rekognitionId": faceId if faceId else "unknown",
                "name": employee_name,
                "timestamp": timestamp,
                "image": object_key
            }
        )

        # Create feedback
        feedback_message = f"Hello {employee_name}, welcome! Your entry has been recorded."
        feedback_data = {
            "visitor": employee_name,
            "feedback": feedback_message,
            "timestamp": timestamp
        }

        # Save feedback JSON in feedback bucket
        feedback_key = object_key.rsplit(".", 1)[0] + ".json"
        s3.put_object(
            Bucket=FEEDBACK_BUCKET,
            Key=feedback_key,
            Body=json.dumps(feedback_data),
            ContentType="application/json"
        )

        return {
            "statusCode": 200,
            "body": json.dumps({
                "message": "Feedback generated",
                "file": feedback_key,
                "timestamp": timestamp
            })
        }

    except Exception as e:
        print(str(e))
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e)})
        }
