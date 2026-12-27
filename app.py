import os
import logging
from io import BytesIO
from datetime import datetime
from uuid import uuid4
from xml.sax.saxutils import escape
from flask import Flask, render_template, request, jsonify, Response, stream_with_context, url_for, send_file
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.exc import IntegrityError
from werkzeug.middleware.proxy_fix import ProxyFix
from ai_processor import process_text, process_text_stream, chat_with_ai, split_text, get_available_providers
from werkzeug.utils import secure_filename
import PyPDF2
from docx import Document
from PIL import Image
import pytesseract
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
import reportlab

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)
app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# Configure the database
# Standard PostgreSQL URL; retain the existing external Neon alias for compatibility.
app.config["SQLALCHEMY_DATABASE_URI"] = (
    os.environ.get("NEON_DATABASE_URL") or os.environ.get("DATABASE_URL")
)
if not app.config["SQLALCHEMY_DATABASE_URI"]:
    raise RuntimeError("DATABASE_URL is required (PostgreSQL connection URL)")
if app.config["SQLALCHEMY_DATABASE_URI"].startswith("postgres://"):
    app.config["SQLALCHEMY_DATABASE_URI"] = app.config["SQLALCHEMY_DATABASE_URI"].replace(
        "postgres://", "postgresql://", 1
    )
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")

def public_url(endpoint):
    return PUBLIC_BASE_URL + url_for(endpoint) if PUBLIC_BASE_URL else url_for(endpoint, _external=True)

app.jinja_env.globals["public_url"] = public_url
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_recycle": 300,
    "pool_pre_ping": True,
}

# Sessions (used only for optional Google sign-in)
from datetime import timedelta
app.secret_key = os.environ.get("SESSION_SECRET")
if not app.secret_key:
    logger.warning("SESSION_SECRET is not set; Google sign-in is disabled")
app.config.update(
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "true").lower() != "false",
    SESSION_COOKIE_HTTPONLY=True,
    # The development preview runs inside a cross-site iframe on replit.com, where
    # Lax cookies are never sent, so sign-in could not stick there. Published app keeps Lax.
    SESSION_COOKIE_SAMESITE="None" if (os.environ.get("REPLIT_DEV_DOMAIN") and os.environ.get("REPLIT_DEPLOYMENT") != "1") else "Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
)

# Configure upload settings
UPLOAD_FOLDER = 'uploads'
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 300 * 1024 * 1024  # 300MB max file size

# Initialize the app with the extension
db.init_app(app)

with app.app_context():
    import models  # noqa: F401
    db.create_all()
    # create_all does not add columns to an existing table
    for column, ddl in (("stripe_customer_id", "VARCHAR(64)"),
                        ("stripe_subscription_id", "VARCHAR(64)"),
                        ("subscription_status", "VARCHAR(32)")):
        db.session.execute(db.text(f'ALTER TABLE "user" ADD COLUMN IF NOT EXISTS {column} {ddl}'))
    db.session.execute(db.text('CREATE INDEX IF NOT EXISTS ix_user_stripe_customer_id ON "user" (stripe_customer_id)'))
    db.session.commit()

from google_auth import google_auth, current_user, google_login_configured
app.register_blueprint(google_auth)
from billing import billing, has_full_access, preview_stream, truncate_for_preview, stripe_configured
from humanizer import humanize_text, HumanizerError
from ai_detector import detect_ai, DetectorError
app.register_blueprint(billing)

PREVIEW_HEADER = 'X-Output-Preview'

VISITOR_COOKIE_NAME = "rewrite_plus_visitor"
VISITOR_COOKIE_MAX_AGE = 60 * 60 * 24 * 730  # Two years

PDF_FONT_NAME = "RewritePlusVera"
PDF_BOLD_FONT_NAME = "RewritePlusVeraBold"
REPORTLAB_FONT_DIR = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
pdfmetrics.registerFont(TTFont(PDF_FONT_NAME, os.path.join(REPORTLAB_FONT_DIR, "Vera.ttf")))
pdfmetrics.registerFont(TTFont(PDF_BOLD_FONT_NAME, os.path.join(REPORTLAB_FONT_DIR, "VeraBd.ttf")))

@app.before_request
def register_unique_visitor():
    """Count each anonymous browser once when it loads the public app."""
    if request.path != "/" or request.method != "GET":
        return

    visitor_key = request.cookies.get(VISITOR_COOKIE_NAME)
    needs_cookie = not visitor_key
    if needs_cookie:
        visitor_key = uuid4().hex

    try:
        visitor = models.Visitor.query.filter_by(visitor_key=visitor_key).first()
        if visitor:
            visitor.last_seen = datetime.utcnow()
            db.session.commit()
        else:
            db.session.add(models.Visitor(visitor_key=visitor_key))
            db.session.commit()
    except IntegrityError:
        # Another simultaneous first visit may have inserted the same key.
        db.session.rollback()
    except Exception:
        db.session.rollback()
        raise

    request._visitor_key = visitor_key
    request._visitor_needs_cookie = needs_cookie

@app.after_request
def set_unique_visitor_cookie(response):
    if getattr(request, "_visitor_needs_cookie", False):
        response.set_cookie(
            VISITOR_COOKIE_NAME,
            request._visitor_key,
            max_age=VISITOR_COOKIE_MAX_AGE,
            httponly=True,
            secure=request.is_secure,
            samesite="Lax",
        )
    return response

@app.route('/')
def index():
    providers = get_available_providers()
    visitor_count = models.Visitor.query.count()
    return render_template(
        'index.html',
        providers=providers,
        visitor_count=visitor_count,
        current_user=current_user(),
        google_login_enabled=google_login_configured(),
        login_error=request.args.get('login_error'),
        full_access=has_full_access(),
        stripe_enabled=stripe_configured(),
        checkout_status=request.args.get('checkout'),
    )

@app.route('/healthz')
def health():
    """Readiness probe without counting a visit or calling an AI provider."""
    try:
        db.session.execute(db.text("SELECT 1"))
        return jsonify(status="ok")
    except Exception:
        db.session.rollback()
        logger.exception("Database readiness check failed")
        return jsonify(status="unavailable"), 503

@app.route('/api/visitors/count')
def visitor_count():
    """Public count for the visible unique-visitor total."""
    return jsonify({"unique_visitors": models.Visitor.query.count()})

@app.route('/favicon.ico')
def favicon():
    return send_file(
        os.path.join(app.root_path, 'generated-icon.png'),
        mimetype='image/png',
        max_age=86400,
    )

@app.route('/company-logo.png')
def company_logo():
    return send_file(
        os.path.join(app.root_path, 'attached_assets', 'zhi_logoc_1787652283138.png'),
        mimetype='image/png',
        max_age=86400,
    )

@app.route('/robots.txt')
def robots():
    sitemap_url = public_url('sitemap')
    return Response(
        "User-agent: *\n"
        "Allow: /\n"
        f"Sitemap: {sitemap_url}\n",
        mimetype='text/plain',
    )

@app.route('/sitemap.xml')
def sitemap():
    homepage_url = escape(public_url('index'))
    return Response(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f'  <url><loc>{homepage_url}</loc><changefreq>weekly</changefreq><priority>1.0</priority></url>\n'
        '</urlset>\n',
        mimetype='application/xml',
    )

def clean_text(text):
    """Clean up text from encoding artifacts and normalize characters"""
    replacements = {
        '�': "'",  # Fix single quotes
        '"': '"',  # Fix double quotes
        '"': '"',  # Fix double quotes
        ''': "'",  # Fix single quotes
        ''': "'",  # Fix single quotes
        '–': '-',  # Fix en-dash
        '—': '-',  # Fix em-dash
        '\u2028': '\n',  # Line separator
        '\u2029': '\n',  # Paragraph separator
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    # Remove any remaining non-printable characters
    text = ''.join(char for char in text if char.isprintable() or char in ['\n', '\t', ' '])

    # Normalize whitespace while preserving paragraph structure
    lines = text.split('\n')
    cleaned_lines = [line.strip() for line in lines]
    text = '\n'.join(line for line in cleaned_lines if line)

    # Ensure consistent paragraph breaks
    text = '\n\n'.join(para.strip() for para in text.split('\n\n') if para.strip())

    return text

UPLOAD_EXTENSIONS = ('.pdf', '.doc', '.docx', '.jpg', '.jpeg', '.png', '.txt')


def extract_file_text(file_path, file_ext):
    """Extract plain text from an uploaded PDF, Word document, image (OCR) or .txt file."""
    text = ""
    if file_ext == '.pdf':
        with open(file_path, 'rb') as pdf_file:
            pdf_reader = PyPDF2.PdfReader(pdf_file)
            for page in pdf_reader.pages:
                page_text = page.extract_text()
                # Clean and preserve paragraph breaks
                text += clean_text(page_text) + "\n\n"
    elif file_ext in ['.doc', '.docx']:
        doc = Document(file_path)
        paragraphs = [clean_text(para.text) for para in doc.paragraphs if para.text.strip()]
        text = '\n\n'.join(paragraphs)
    elif file_ext in ['.jpg', '.jpeg', '.png']:
        text = clean_text(pytesseract.image_to_string(Image.open(file_path)))
    elif file_ext == '.txt':
        with open(file_path, 'rb') as txt_file:
            text = txt_file.read().decode('utf-8-sig', errors='replace').replace('\r\n', '\n')
    else:
        raise ValueError('Unsupported file format')
    return text


@app.route('/upload', methods=['POST'])
def upload_file():
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file uploaded'}), 400

        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        filename = secure_filename(file.filename)
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)

        file_ext = os.path.splitext(filename)[1].lower()

        try:
            if file_ext not in UPLOAD_EXTENSIONS:
                os.remove(file_path)
                return jsonify({'error': 'Unsupported file format'}), 400
            text = extract_file_text(file_path, file_ext)

            # Clean up the file after extraction
            os.remove(file_path)

            # Ensure consistent paragraph breaks
            text = '\n\n'.join(para.strip() for para in text.split('\n\n') if para.strip())

            # Split into chunks if text is large
            chunks = split_text(text)
            total_chunks = len(chunks)

            # Create document entry
            document = models.TextEntry(
                original_text=text,
                processed_text="",
                action="upload",
                complexity="",
                total_chunks=total_chunks
            )
            db.session.add(document)
            db.session.commit()

            # Create chunks
            for i, chunk_text in enumerate(chunks, 1):
                chunk = models.DocumentChunk(
                    document_id=document.id,
                    chunk_number=i,
                    original_chunk=chunk_text,
                    is_processed=False
                )
                db.session.add(chunk)
            db.session.commit()

            return jsonify({
                'document_id': document.id,
                'current_chunk': 1,
                'total_chunks': total_chunks,
                'text': text
            })

        except Exception as e:
            logger.error(f"Error processing file: {str(e)}")
            # Clean up on error
            if os.path.exists(file_path):
                os.remove(file_path)
            return jsonify({'error': f'Error processing file: {str(e)}'}), 500

    except Exception as e:
        logger.error(f"Error in upload: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/process', methods=['POST'])
def process():
    try:
        data = request.get_json()
        if not data or 'text' not in data:
            return jsonify({'error': 'No text provided'}), 400

        text = data['text']
        action = data.get('action', 'rewrite')
        sophistication = data.get('sophistication', '')
        length = data.get('length', '')
        maintain_length = data.get('maintain_length', False)
        author_style = data.get('author_style', '')
        custom_parameters = data.get('custom_parameters', '')
        provider = data.get('provider', None)

        logger.debug(f"Processing text with action: {action}, author_style: {author_style}, provider: {provider}")

        if data.get('stream'):
            gen = process_text_stream(
                text=text,
                action=action,
                sophistication=sophistication,
                length=length,
                maintain_length=maintain_length,
                author_style=author_style,
                custom_parameters=custom_parameters,
                provider=provider
            )
            full = has_full_access()
            return Response(
                stream_with_context(gen if full else preview_stream(gen)),
                mimetype='text/plain; charset=utf-8',
                headers={'X-Accel-Buffering': 'no', 'Cache-Control': 'no-cache',
                         PREVIEW_HEADER: '0' if full else '1'}
            )

        result = process_text(
            text=text,
            action=action,
            sophistication=sophistication,
            length=length,
            maintain_length=maintain_length,
            author_style=author_style,
            custom_parameters=custom_parameters,
            provider=provider
        )

        full = has_full_access()
        return jsonify({'result': result if full else truncate_for_preview(result), 'preview': not full})
    except Exception as e:
        logger.error(f"Error in /process: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/download', methods=['POST'])
def download_output():
    """Create a real TXT, Word, or PDF file from the current output."""
    data = request.get_json(silent=True) or {}
    text = data.get('text', '')
    file_format = str(data.get('format', 'txt')).lower()
    output_type = {'homework': 'homework_answer', 'humanized': 'humanized_output'}.get(
        data.get('output_type'), 'rewrite_output')
    doc_title = {'homework_answer': 'Homework Answer', 'humanized_output': 'Humanized Output'}.get(
        output_type, 'Rewritten Text')

    if not isinstance(text, str) or not text.strip():
        return jsonify({'error': 'No output text provided'}), 400
    if len(text) > 5_000_000:
        return jsonify({'error': 'The output is too large to download'}), 413
    if file_format not in {'txt', 'docx', 'pdf'}:
        return jsonify({'error': 'Unsupported download format'}), 400

    buffer = BytesIO()

    if file_format == 'txt':
        buffer.write(text.encode('utf-8'))
        mimetype = 'text/plain; charset=utf-8'
        extension = 'txt'
    elif file_format == 'docx':
        document = Document()
        document.add_heading(doc_title, level=1)
        for paragraph in text.splitlines():
            document.add_paragraph(paragraph)
        document.save(buffer)
        mimetype = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        extension = 'docx'
    else:
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'OutputTitle',
            parent=styles['Title'],
            fontName=PDF_BOLD_FONT_NAME,
            alignment=TA_CENTER,
            spaceAfter=18,
        )
        body_style = ParagraphStyle(
            'OutputBody',
            parent=styles['BodyText'],
            fontName=PDF_FONT_NAME,
            fontSize=11,
            leading=16,
            spaceAfter=10,
        )
        pdf = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=0.75 * inch,
            leftMargin=0.75 * inch,
            topMargin=0.75 * inch,
            bottomMargin=0.75 * inch,
            title=doc_title,
        )
        story = [
            Paragraph(doc_title, title_style)
        ]
        for block in text.split('\n\n'):
            safe_block = escape(block.strip()).replace('\n', '<br/>')
            if safe_block:
                story.append(Paragraph(safe_block, body_style))
                story.append(Spacer(1, 4))
        pdf.build(story)
        mimetype = 'application/pdf'
        extension = 'pdf'

    buffer.seek(0)
    return send_file(
        buffer,
        mimetype=mimetype,
        as_attachment=True,
        download_name=f'{output_type}.{extension}'
    )

@app.route('/process_chunk', methods=['POST'])
def process_chunk_route():
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'No data provided'}), 400

        document_id = data.get('document_id')
        chunk_number = data.get('chunk_number')
        action = data.get('action', 'rewrite')
        sophistication = data.get('sophistication', '')
        length = data.get('length', '')
        author_style = data.get('author_style', '')
        custom_parameters = data.get('custom_parameters', '')
        provider = data.get('provider', None)

        # Get document and chunk
        document = models.TextEntry.query.get(document_id)
        if not document:
            return jsonify({'error': 'Document not found'}), 404

        chunk = models.DocumentChunk.query.filter_by(
            document_id=document_id,
            chunk_number=chunk_number
        ).first()
        if not chunk:
            return jsonify({'error': 'Chunk not found'}), 404

        if data.get('stream'):
            chunk_id = chunk.id

            full = has_full_access()

            def generate():
                collected = []
                for piece in process_text_stream(
                    text=chunk.original_chunk,
                    action=action,
                    sophistication=sophistication,
                    length=length,
                    author_style=author_style,
                    custom_parameters=custom_parameters,
                    provider=provider
                ):
                    collected.append(piece)
                    yield piece
                # Save the full result once streaming finishes
                try:
                    saved_chunk = models.DocumentChunk.query.get(chunk_id)
                    if saved_chunk:
                        saved_chunk.processed_chunk = ''.join(collected)
                        saved_chunk.is_processed = True
                        db.session.commit()
                except Exception as save_err:
                    logger.error(f"Failed to save streamed chunk: {save_err}")
                    db.session.rollback()

            return Response(
                stream_with_context(generate() if full else preview_stream(generate())),
                mimetype='text/plain; charset=utf-8',
                headers={'X-Accel-Buffering': 'no', 'Cache-Control': 'no-cache',
                         PREVIEW_HEADER: '0' if full else '1'}
            )

        # Process the chunk
        processed_text = process_text(
            text=chunk.original_chunk,
            action=action,
            sophistication=sophistication,
            length=length,
            author_style=author_style,
            custom_parameters=custom_parameters,
            provider=provider
        )

        # Update chunk
        chunk.processed_chunk = processed_text
        chunk.is_processed = True
        db.session.commit()

        return jsonify({
            'chunk': _chunk_for_viewer(chunk),
            'total_chunks': document.total_chunks
        })

    except Exception as e:
        logger.error(f"Error in /process_chunk: {str(e)}")
        return jsonify({'error': str(e)}), 500

def _chunk_for_viewer(chunk):
    """Saved output is stored in full; non-subscribers see the preview share."""
    data = chunk.to_dict()
    if data.get('processed_chunk') and not has_full_access():
        data['processed_chunk'] = truncate_for_preview(data['processed_chunk'])
        data['preview'] = True
    return data

@app.route('/get_chunk', methods=['POST'])
def get_chunk():
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'No data provided'}), 400

        document_id = data.get('document_id')
        chunk_number = data.get('chunk_number')

        # Get document and chunk
        document = models.TextEntry.query.get(document_id)
        if not document:
            return jsonify({'error': 'Document not found'}), 404

        chunk = models.DocumentChunk.query.filter_by(
            document_id=document_id,
            chunk_number=chunk_number
        ).first()
        if not chunk:
            return jsonify({'error': 'Chunk not found'}), 404

        return jsonify({
            'chunk': _chunk_for_viewer(chunk),
            'total_chunks': document.total_chunks,
            'text': chunk.original_chunk
        })

    except Exception as e:
        logger.error(f"Error in /get_chunk: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/extract_text', methods=['POST'])
def extract_text_route():
    """Return the text of an uploaded file without creating a paged document (used by the Humanized Output box)."""
    file = request.files.get('file')
    if not file or file.filename == '':
        return jsonify({'error': 'No file uploaded'}), 400
    filename = secure_filename(file.filename)
    file_ext = os.path.splitext(filename)[1].lower()
    if file_ext not in UPLOAD_EXTENSIONS:
        return jsonify({'error': 'File type not supported. Please upload a PDF, Word document, image (JPG/PNG) or .txt file.'}), 400
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{uuid4().hex}{file_ext}")
    file.save(file_path)
    try:
        text = extract_file_text(file_path, file_ext)
        text = '\n\n'.join(para.strip() for para in text.split('\n\n') if para.strip())
        if not text:
            return jsonify({'error': 'No text could be found in that file.'}), 400
        return jsonify({'text': text})
    except Exception as e:
        logger.error(f"Error in /extract_text: {e}")
        return jsonify({'error': f'Error reading file: {e}'}), 500
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)


@app.route('/humanize', methods=['POST'])
def humanize():
    data = request.get_json(silent=True) or {}
    text = data.get('text', '')
    if not text.strip():
        return jsonify({'error': 'There is no text to humanize yet.'}), 400
    try:
        result, meta = humanize_text(text)
        return jsonify({'result': result, **meta})
    except HumanizerError as e:
        logger.error(f"Error in /humanize: {e}")
        return jsonify({'error': str(e)}), 502


@app.route('/detect', methods=['POST'])
def detect():
    data = request.get_json(silent=True) or {}
    try:
        return jsonify(detect_ai(data.get('text', '')))
    except DetectorError as e:
        logger.error(f"Error in /detect: {e}")
        return jsonify({'error': str(e)}), 502


@app.route('/chat', methods=['POST'])
def chat():
    try:
        data = request.get_json()
        if not data or 'message' not in data:
            return jsonify({'error': 'No message provided'}), 400

        message = data['message']
        context = data.get('context', '')
        provider = data.get('provider', None)

        response = chat_with_ai(message, context, provider=provider)

        # Save chat message to database
        chat_message = models.ChatMessage(
            message=message,
            response=response,
            context=context
        )
        db.session.add(chat_message)
        db.session.commit()

        full = has_full_access()
        return jsonify({'response': response if full else truncate_for_preview(response), 'preview': not full})
    except Exception as e:
        logger.error(f"Error in /chat: {str(e)}")
        return jsonify({'error': str(e)}), 500