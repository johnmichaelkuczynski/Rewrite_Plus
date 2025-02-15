from datetime import datetime
from app import db

class TextEntry(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    original_text = db.Column(db.Text, nullable=False)
    processed_text = db.Column(db.Text, nullable=False)
    action = db.Column(db.String(50), nullable=False)  # rewrite, summarize, expand
    complexity = db.Column(db.String(100), nullable=False)  # Increased from 20 to 100 characters
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'original_text': self.original_text,
            'processed_text': self.processed_text,
            'action': self.action,
            'complexity': self.complexity,
            'created_at': self.created_at.isoformat()
        }

class ChatMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    message = db.Column(db.Text, nullable=False)
    response = db.Column(db.Text, nullable=False)
    context = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'message': self.message,
            'response': self.response,
            'context': self.context,
            'created_at': self.created_at.isoformat()
        }