import qrcode
from qrcode.image.styledpil import StyledPilImage
from qrcode.image.styles.moduledrawers import RoundedModuleDrawer
from qrcode.image.styles.colormasks import RadialGradiantColorMask
from PIL import Image, ImageDraw
import os
import hashlib
import base64
from datetime import datetime
import json
import logging

logger = logging.getLogger(__name__)

def generate_qr_code(student_id: int, roll_number: str, student_name: str):
    """Generate styled QR code with student information"""
    try:
        # Create data payload
        qr_payload = {
            "type": "mess_attendance",
            "student_id": student_id,
            "roll_number": roll_number,
            "name": student_name,
            "timestamp": datetime.now().isoformat()
        }
        
        # Add hash for security
        data_string = f"{student_id}:{roll_number}:{student_name}"
        hash_key = hashlib.sha256(data_string.encode()).hexdigest()[:16]
        qr_payload["hash"] = hash_key
        
        qr_data = json.dumps(qr_payload)
        
        # Create QR code instance
        qr = qrcode.QRCode(
            version=5,
            error_correction=qrcode.constants.ERROR_CORRECT_H,
            box_size=10,
            border=4,
        )
        qr.add_data(qr_data)
        qr.make(fit=True)
        
        # Create styled QR code
        qr_image = qr.make_image(
            image_factory=StyledPilImage,
            module_drawer=RoundedModuleDrawer(),
            color_mask=RadialGradiantColorMask(
                center_color=(0, 100, 200),
                edge_color=(0, 200, 255)
            )
        )
        
        # Add custom logo/icon in center (optional)
        qr_image = qr_image.convert('RGB')
        logo_size = 60
        logo = Image.new('RGB', (logo_size, logo_size), (255, 255, 255))
        draw = ImageDraw.Draw(logo)
        draw.ellipse([(5, 5), (logo_size-5, logo_size-5)], fill=(0, 100, 200))
        
        # Paste logo in center
        qr_width, qr_height = qr_image.size
        logo_position = ((qr_width - logo_size) // 2, (qr_height - logo_size) // 2)
        qr_image.paste(logo, logo_position)
        
        # Save QR code
        filename = f"qr_{student_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        filepath = os.path.join("static/qrcodes", filename)
        qr_image.save(filepath, quality=95)
        
        logger.info(f"QR code generated for student {roll_number}")
        
        return filepath, qr_data
        
    except Exception as e:
        logger.error(f"QR code generation failed: {str(e)}")
        raise

def verify_qr_code(qr_data: str):
    """Verify QR code and extract student information"""
    try:
        # Parse QR data
        payload = json.loads(qr_data)
        
        # Validate type
        if payload.get('type') != 'mess_attendance':
            return {'valid': False, 'error': 'Invalid QR code type'}
        
        student_id = payload.get('student_id')
        roll_number = payload.get('roll_number')
        provided_hash = payload.get('hash')
        
        # Verify hash
        data_string = f"{student_id}:{roll_number}:{payload.get('name')}"
        expected_hash = hashlib.sha256(data_string.encode()).hexdigest()[:16]
        
        if provided_hash != expected_hash:
            return {'valid': False, 'error': 'QR code tampered'}
        
        # Check timestamp (optional: reject old QR codes)
        timestamp = payload.get('timestamp')
        if timestamp:
            qr_time = datetime.fromisoformat(timestamp)
            if (datetime.now() - qr_time).days > 30:
                return {'valid': False, 'error': 'QR code expired'}
        
        return {
            'valid': True,
            'student_id': student_id,
            'roll_number': roll_number,
            'name': payload.get('name')
        }
        
    except json.JSONDecodeError:
        # Try legacy format
        try:
            parts = qr_data.split(':')
            if len(parts) == 3 and parts[0] == "STUDENT":
                return {
                    'valid': True,
                    'student_id': int(parts[2]),
                    'roll_number': parts[1],
                    'name': ''
                }
        except:
            pass
        
        return {'valid': False, 'error': 'Invalid QR code format'}
    except Exception as e:
        logger.error(f"QR verification error: {str(e)}")
        return {'valid': False, 'error': str(e)}