import sys

class NotificationEngine:
    @staticmethod
    def send_email(to_address, subject, body):
        if not to_address:
            return
        
        # MOCK SMTP DISPATCHER
        print("\n" + "="*50)
        print("📧 [MOCK EMAIL DISPATCH]")
        print(f"TO: {to_address}")
        print(f"SUBJECT: {subject}")
        print("-" * 50)
        print(body)
        print("="*50 + "\n")
        
        # When moving to production with SendGrid or SMTP:
        # 1. import smtplib
        # 2. server = smtplib.SMTP('smtp.mailprovider.com', 587)
        # 3. server.sendmail(...)

    @staticmethod
    def send_sms(to_phone, message):
        if not to_phone:
            return
            
        # MOCK SMS DISPATCHER
        print("\n" + "="*50)
        print("📱 [MOCK SMS DISPATCH]")
        print(f"TO: {to_phone}")
        print("-" * 50)
        print(message)
        print("="*50 + "\n")
        
    @staticmethod
    def send_admin_alert(subject, message):
        """Broadcasts critical alerts to the leadership/admin group."""
        # Simple mock broadcast
        print("\n" + "🚨" * 25)
        print("🚨 [ADMIN BROADCAST ALERT] 🚨")
        print(f"SUBJECT: {subject}")
        print("-" * 50)
        print(message)
        print("🚨" * 25 + "\n")

def send_notification(user_id, subject, message):
    """Router for notifications based on user preferences."""
    # In a real app, you would fetch user preferences from DB
    engine = NotificationEngine()
    engine.send_email("user@example.com", subject, message)
    engine.send_sms("555-0199", message)

def send_admin_alert(subject, message):
    """Helper to send alerts specifically to admins."""
    NotificationEngine.send_admin_alert(subject, message)
