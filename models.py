from datetime import datetime
from app import db

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    google_id = db.Column(db.String(64), unique=True)
    email = db.Column(db.String(120), unique=True)
    display_name = db.Column(db.String(120))
    stripe_customer_id = db.Column(db.String(64), index=True)
    stripe_subscription_id = db.Column(db.String(64))
    subscription_status = db.Column(db.String(32))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'displayName': self.display_name,
        }

class LoginVisit(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    email = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Visitor(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    visitor_key = db.Column(db.String(64), unique=True, nullable=False, index=True)
    first_seen = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    last_seen = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

class TextEntry(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    original_text = db.Column(db.Text, nullable=False)
    processed_text = db.Column(db.Text, nullable=False)
    action = db.Column(db.String(50), nullable=False)  # rewrite, summarize, expand
    complexity = db.Column(db.String(100), nullable=False)  # Increased from 20 to 100 characters
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    # Add total chunks field to track pagination
    total_chunks = db.Column(db.Integer, default=1)
    # Add chunks relationship
    chunks = db.relationship('DocumentChunk', backref='document', lazy=True)

    def to_dict(self):
        return {
            'id': self.id,
            'original_text': self.original_text,
            'processed_text': self.processed_text,
            'action': self.action,
            'complexity': self.complexity,
            'created_at': self.created_at.isoformat(),
            'total_chunks': self.total_chunks,
            'current_chunk': min(len(self.chunks), self.total_chunks)
        }

class DocumentChunk(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('text_entry.id'), nullable=False)
    chunk_number = db.Column(db.Integer, nullable=False)  # Position in document
    original_chunk = db.Column(db.Text, nullable=False)  # Original text chunk
    processed_chunk = db.Column(db.Text)  # Processed version (nullable until processed)
    is_processed = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'document_id': self.document_id,
            'chunk_number': self.chunk_number,
            'original_chunk': self.original_chunk,
            'processed_chunk': self.processed_chunk,
            'is_processed': self.is_processed,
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