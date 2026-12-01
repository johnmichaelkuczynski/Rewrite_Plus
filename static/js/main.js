document.addEventListener('DOMContentLoaded', function() {
    const inputText = document.getElementById('inputText');
    const outputText = document.getElementById('outputText');
    const chatInput = document.getElementById('chatInput');
    const chatOutput = document.getElementById('chatOutput');
    const loadingSpinner = document.getElementById('loadingSpinner');
    const cacheMessage = document.getElementById('cacheMessage');
    const dropZone = document.getElementById('dropZone');
    const fileInput = document.getElementById('fileInput');
    const sophisticationInput = document.getElementById('sophisticationInput');
    const sophisticationSlider = document.getElementById('sophisticationSlider');
    const outputLength = document.getElementById('outputLength');
    const providerSelect = document.getElementById('providerSelect');
    const rewriteMode = document.getElementById('rewriteMode');
    const homeworkMode = document.getElementById('homeworkMode');
    const homeworkParameters = document.getElementById('homeworkParameters');
    const homeworkActionPanel = document.getElementById('homeworkActionPanel');
    const homeworkSubmitBtn = document.getElementById('homeworkSubmitBtn');
    const inputTextLabel = document.getElementById('inputTextLabel');
    const outputTextLabel = document.getElementById('outputTextLabel');
    const modeDescription = document.getElementById('modeDescription');
    const authorStyleHelp = document.getElementById('authorStyleHelp');

    function getProvider() {
        return providerSelect ? providerSelect.value : 'anthropic';
    }

    function isHomeworkMode() {
        return homeworkMode && homeworkMode.checked;
    }

    const customInstructions = document.getElementById('customInstructions');

    function getCustomParameters() {
        const parts = [];
        if (isHomeworkMode() && homeworkParameters && homeworkParameters.value.trim()) {
            parts.push(homeworkParameters.value.trim());
        }
        if (customInstructions && customInstructions.value.trim()) {
            parts.push(customInstructions.value.trim());
        }
        return parts.join('\n');
    }

    function updateModeUI() {
        const homework = isHomeworkMode();
        inputTextLabel.textContent = homework ? 'Homework Question or Assignment:' : 'Input Text:';
        outputTextLabel.textContent = homework ? 'Homework Answer:' : 'Processed Text:';
        inputText.placeholder = homework
            ? 'Enter a homework question or assignment, e.g., Explain why the gold standard would hurt the USA economy in 2026...'
            : 'Enter your text here or upload a document above...';
        modeDescription.textContent = homework
            ? 'Answer a question or assignment directly using your selected length, level, style, and custom parameters.'
            : 'Rewrite existing text while preserving its meaning.';
        homeworkActionPanel.classList.toggle('d-none', !homework);

        document.getElementById('rewriteBtn').textContent = homework ? 'Answer Homework' : 'Rewrite';
        document.getElementById('quickRewriteBtn').textContent = homework ? 'Answer Homework' : 'Quick Rewrite';
        document.getElementById('styleRewriteBtn').textContent = homework ? 'Answer in Style' : 'Rewrite in Style';
        document.getElementById('customInstructionsBtn').textContent = homework ? 'Answer with Instructions' : 'Rewrite with Instructions';
        document.getElementById('summarizeBtn').classList.toggle('d-none', homework);
        document.getElementById('expandBtn').classList.toggle('d-none', homework);
        authorStyleHelp.textContent = homework
            ? 'Press Enter or click the button to answer in the selected author’s style'
            : 'Press Enter or click the button to rewrite in the author’s style';
    }

    rewriteMode.addEventListener('change', updateModeUI);
    homeworkMode.addEventListener('change', updateModeUI);
    updateModeUI();

    // Remove Markdown symbols (**bold**, # headings, * bullets, code fences) from AI output
    function stripMarkdown(text) {
        return text
            .replace(/^```[^\n]*\n?/gm, '')
            .replace(/^[ \t]*([-*_])([ \t]*\1){2,}[ \t]*$/gm, '')
            .replace(/^[ \t]{0,3}#{1,6}[ \t]+/gm, '')
            .replace(/^([ \t]*)[*+][ \t]+/gm, '$1- ')
            .replace(/\*\*\*([^*\n]+?)\*\*\*/g, '$1')
            .replace(/\*\*([^\n]+?)\*\*/g, '$1')
            .replace(/__([^_\n]+?)__/g, '$1')
            .replace(/(^|[^\w*])\*(?!\s)([^*\n]+?)\*(?!\w)/g, '$1$2')
            .replace(/`([^`\n]+)`/g, '$1')
            .replace(/\*\*/g, '');
    }

    const previewNotice = document.getElementById('previewNotice');
    function setPreviewNotice(show) {
        if (previewNotice) previewNotice.classList.toggle('d-none', !show);
    }

    // Stream a processing request and write pieces into the output box as they arrive
    async function streamToOutput(url, payload) {
        const response = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ...payload, stream: true })
        });

        const contentType = response.headers.get('Content-Type') || '';
        if (!response.ok || contentType.includes('application/json')) {
            let errMsg = 'An error occurred. Please try again later.';
            try {
                const data = await response.json();
                if (data.error) errMsg = data.error;
            } catch (e) { /* ignore */ }
            throw new Error(errMsg);
        }

        outputText.value = '';
        setPreviewNotice(false);
        const isPreview = response.headers.get('X-Output-Preview') === '1';
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let raw = '';
        while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            raw += decoder.decode(value, { stream: true });
            outputText.value = stripMarkdown(raw);
            outputText.scrollTop = outputText.scrollHeight;
        }
        raw += decoder.decode();
        outputText.value = stripMarkdown(raw);
        setPreviewNotice(isPreview && raw.trim().length > 0);
    }

    // Define sophistication levels globally
    const sophisticationLevels = [
        "12-year-old", "middle school", "freshman in high school",
        "junior in high school", "senior in high school", "freshman in college",
        "junior in college", "college graduate", "master's student", "PhD"
    ];

    // Enhanced paste event handler with better formatting
    inputText.addEventListener('paste', function(e) {
        e.preventDefault();
        const text = e.clipboardData.getData('text/plain');

        // Enhanced text formatting
        const formattedText = text
            // Normalize line endings
            .replace(/\r\n/g, '\n')
            .replace(/\r/g, '\n')
            // Remove excessive blank lines but preserve paragraph breaks
            .replace(/\n{3,}/g, '\n\n')
            // Add line breaks after sentences for readability
            .replace(/([.!?])\s+(?=[A-Z])/g, '$1\n')
            // Preserve indentation
            .replace(/^[ \t]+/gm, match => match)
            // Ensure consistent paragraph spacing
            .split('\n\n')
            .map(para => para.trim())
            .filter(para => para.length > 0)
            .join('\n\n');

        // Insert the formatted text
        const start = this.selectionStart;
        const end = this.selectionEnd;
        this.value = this.value.substring(0, start) + formattedText + this.value.substring(end);
        this.selectionStart = this.selectionEnd = start + formattedText.length;
    });

    // Improved tab handling with custom indent size
    inputText.addEventListener('keydown', function(e) {
        if (e.key === 'Tab') {
            e.preventDefault();
            const start = this.selectionStart;
            const end = this.selectionEnd;

            if (e.shiftKey) {
                // Handle unindent
                const beforeSelection = this.value.substring(0, start);
                const selectedText = this.value.substring(start, end);
                const afterSelection = this.value.substring(end);

                // Remove one level of indentation from each line
                const unindentedText = selectedText.replace(/^    /gm, '');
                this.value = beforeSelection + unindentedText + afterSelection;

                // Adjust selection
                this.selectionStart = start;
                this.selectionEnd = start + unindentedText.length;
            } else {
                // Handle indent
                const indentSize = 4;
                const indent = ' '.repeat(indentSize);

                if (start === end) {
                    // No selection, just insert indent
                    this.value = this.value.substring(0, start) + indent + this.value.substring(end);
                    this.selectionStart = this.selectionEnd = start + indentSize;
                } else {
                    // Indent selected lines
                    const beforeSelection = this.value.substring(0, start);
                    const selectedText = this.value.substring(start, end);
                    const afterSelection = this.value.substring(end);

                    // Add indentation to each line in selection
                    const indentedText = selectedText.replace(/^/gm, indent);
                    this.value = beforeSelection + indentedText + afterSelection;

                    // Adjust selection
                    this.selectionStart = start;
                    this.selectionEnd = start + indentedText.length;
                }
            }
        }
    });

    // Add clear button functionality for both input and output
    document.getElementById('clearInputBtn').addEventListener('click', function() {
        inputText.value = '';
        inputText.focus();
    });

    document.getElementById('clearOutputBtn').addEventListener('click', function() {
        outputText.value = '';
        setPreviewNotice(false);
        outputText.focus();
    });

    // Drop the subscription preview note so it is not humanized or scanned as part of the text.
    function withoutPreviewNote(text) {
        return text.replace(/\n*\[Preview: you are seeing part of this response\.[^\]]*\]\s*$/, '').trim();
    }

    const humanizeBtn = document.getElementById('humanizeBtn');
    const humanizedText = document.getElementById('humanizedText');
    const humanizeStatus = document.getElementById('humanizeStatus');

    const copyHumanizedBtn = document.getElementById('copyHumanizedBtn');
    copyHumanizedBtn.addEventListener('click', async function() {
        const text = humanizedText.value;
        if (!text.trim()) {
            showError('There is no humanized output to copy yet');
            return;
        }
        try {
            await navigator.clipboard.writeText(text);
        } catch (e) {
            // Fallback for browsers/iframes that block the Clipboard API.
            humanizedText.select();
            document.execCommand('copy');
            humanizedText.setSelectionRange(0, 0);
        }
        copyHumanizedBtn.textContent = 'Copied';
        setTimeout(() => { copyHumanizedBtn.textContent = 'Copy'; }, 1500);
    });

    const copyOutputBtn = document.getElementById('copyOutputBtn');
    copyOutputBtn.addEventListener('click', async function() {
        const text = withoutPreviewNote(outputText.value);
        if (!text.trim()) {
            showError('There is no processed text to copy yet');
            return;
        }
        try {
            await navigator.clipboard.writeText(text);
        } catch (e) {
            // Fallback for browsers/iframes that block the Clipboard API.
            const helper = document.createElement('textarea');
            helper.value = text;
            helper.style.position = 'fixed';
            helper.style.opacity = '0';
            document.body.appendChild(helper);
            helper.select();
            document.execCommand('copy');
            helper.remove();
        }
        copyOutputBtn.textContent = 'Copied';
        setTimeout(() => { copyOutputBtn.textContent = 'Copy'; }, 1500);
    });

    const rehumanizeBtn = document.getElementById('rehumanizeBtn');
    const uploadHumanizeBtn = document.getElementById('uploadHumanizeBtn');
    const humanizeFileInput = document.getElementById('humanizeFileInput');
    let lastHumanizedResult = '';

    // The box button reads "Rehumanize" while it holds the humanizer's own result, and
    // "Humanize This Text" when the user has typed, pasted or uploaded their own text.
    function updateBoxHumanizeLabel() {
        if (rehumanizeBtn.disabled) return;
        const own = humanizedText.value.trim() && humanizedText.value !== lastHumanizedResult;
        rehumanizeBtn.textContent = own ? 'Humanize This Text' : 'Rehumanize';
    }

    humanizedText.addEventListener('input', () => {
        if (humanizedText.value !== lastHumanizedResult) humanizeStatus.textContent = '';
        updateBoxHumanizeLabel();
    });

    async function loadFileIntoHumanizeBox(file) {
        if (!file) return;
        const ext = '.' + file.name.split('.').pop().toLowerCase();
        if (!['.pdf', '.doc', '.docx', '.jpg', '.jpeg', '.png', '.txt'].includes(ext)) {
            showError('File type not supported. Please upload a PDF, Word document, image (JPG/PNG) or .txt file.');
            return;
        }
        if (file.size > 300 * 1024 * 1024) {
            showError('File is too large. Maximum file size is 300MB.');
            return;
        }
        const formData = new FormData();
        formData.append('file', file);
        uploadHumanizeBtn.disabled = true;
        uploadHumanizeBtn.textContent = 'Reading file...';
        try {
            const response = await fetch('/extract_text', { method: 'POST', body: formData });
            const data = await response.json();
            if (!response.ok || data.error) throw new Error(data.error || 'Unable to read the file');
            humanizedText.value = data.text;
            humanizeStatus.textContent = '';
            updateBoxHumanizeLabel();
        } catch (error) {
            showError(error.message || 'Unable to read the file');
        } finally {
            uploadHumanizeBtn.disabled = false;
            uploadHumanizeBtn.textContent = 'Upload File';
            humanizeFileInput.value = '';
        }
    }

    uploadHumanizeBtn.addEventListener('click', () => humanizeFileInput.click());
    humanizeFileInput.addEventListener('change', (e) => loadFileIntoHumanizeBox(e.target.files[0]));
    humanizedText.addEventListener('dragover', (e) => {
        e.preventDefault();
        humanizedText.classList.add('dragover');
    });
    humanizedText.addEventListener('dragleave', () => humanizedText.classList.remove('dragover'));
    humanizedText.addEventListener('drop', (e) => {
        humanizedText.classList.remove('dragover');
        if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
            e.preventDefault();
            loadFileIntoHumanizeBox(e.dataTransfer.files[0]);
        } else {
            setTimeout(updateBoxHumanizeLabel, 0); // dropped plain text
        }
    });

    // Humanize the processed text, or humanize whatever is in the Humanized Output box.
    async function runHumanizer(again) {
        const button = again ? rehumanizeBtn : humanizeBtn;
        const idleLabel = button.textContent;
        const text = again
            ? humanizedText.value.trim()
            : withoutPreviewNote(outputText.value.trim());
        if (!text) {
            showError(again ? 'Type, paste or upload text in the Humanized Output box first' : 'There is no output to humanize yet');
            return;
        }
        humanizeBtn.disabled = true;
        rehumanizeBtn.disabled = true;
        button.textContent = (again && idleLabel === 'Rehumanize') ? 'Rehumanizing...' : 'Humanizing...';
        humanizeStatus.textContent = '';
        try {
            const response = await fetch('/humanize', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ text })
            });
            const data = await response.json();
            if (!response.ok || data.error) {
                throw new Error(data.error || 'Unable to humanize the output');
            }
            humanizedText.value = data.result;
            lastHumanizedResult = data.result;
            humanizeStatus.textContent = (data.human_score !== undefined && data.human_score !== null)
                ? `Human score: ${data.human_score}%` : '';
            humanizedText.scrollIntoView({ behavior: 'smooth', block: 'start' });
        } catch (error) {
            showError(error.message || 'Unable to humanize the output');
        } finally {
            humanizeBtn.disabled = false;
            rehumanizeBtn.disabled = false;
            button.textContent = idleLabel;
            updateBoxHumanizeLabel();
        }
    }

    humanizeBtn.addEventListener('click', () => runHumanizer(false));
    rehumanizeBtn.addEventListener('click', () => runHumanizer(true));

    // Automatic AI detection (GPTZero) for the input, processed and humanized boxes.
    // A box is scanned once its text has stopped changing for a moment and no job is running.
    const AI_SCAN_MIN_CHARS = 100;
    const AI_SCAN_SETTLE_MS = 2000;
    const aiWatchers = Array.from(document.querySelectorAll('.ai-score')).map(badge => ({
        badge,
        box: document.getElementById(badge.dataset.for),
        lastValue: '',
        changedAt: 0,
        scanned: '',
        inFlight: false
    }));

    function aiJobRunning() {
        return getComputedStyle(loadingSpinner).display !== 'none' || humanizeBtn.disabled;
    }

    function setAiBadge(w, text, cls, title) {
        w.badge.textContent = text;
        w.badge.className = 'ai-score small' + (cls ? ' ' + cls : '');
        w.badge.title = title || '';
    }

    async function scanAi(w, text) {
        w.inFlight = true;
        w.scanned = text;
        setAiBadge(w, 'Checking for AI...', 'ai-pending');
        try {
            const response = await fetch('/detect', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ text })
            });
            const data = await response.json();
            if (withoutPreviewNote(w.box.value.trim()) !== text) return; // text changed; the next tick rescans
            if (!response.ok || data.error) {
                setAiBadge(w, 'AI check failed', 'ai-pending', data.error || '');
                return;
            }
            let label = `AI ${data.ai}% · Human ${data.human}%`;
            if (data.mixed) label += ` · Mixed ${data.mixed}%`;
            const cls = data.ai >= 60 ? 'ai-high' : (data.ai >= 30 ? 'ai-mid' : 'ai-low');
            setAiBadge(w, label, cls, data.message || '');
        } catch (error) {
            if (withoutPreviewNote(w.box.value.trim()) === text) setAiBadge(w, 'AI check failed', 'ai-pending', String(error));
        } finally {
            w.inFlight = false;
        }
    }

    setInterval(function() {
        const now = Date.now();
        aiWatchers.forEach(w => {
            const text = withoutPreviewNote(w.box.value.trim());
            if (text !== w.lastValue) {
                w.lastValue = text;
                w.changedAt = now;
                if (text !== w.scanned && !w.inFlight) setAiBadge(w, '');
                return;
            }
            if (w.inFlight || text === w.scanned || now - w.changedAt < AI_SCAN_SETTLE_MS) return;
            if (!text || text.length < AI_SCAN_MIN_CHARS || text.startsWith('data:image')) {
                w.scanned = text;
                setAiBadge(w, '');
                return;
            }
            if (aiJobRunning()) return;
            scanAi(w, text);
        });
    }, 500);

    document.getElementById('clearChatBtn').addEventListener('click', function() {
        chatOutput.value = '';
        chatOutput.focus();
    });

    function showMessage(element, message, duration = 5000) {
        element.textContent = message;
        element.style.display = 'block';
        element.classList.add('show');
        setTimeout(() => {
            element.classList.remove('show');
            setTimeout(() => {
                element.style.display = 'none';
            }, 300);
        }, duration);
    }

    function showError(message) {
        const errorDiv = document.getElementById('errorMessage');
        showMessage(errorDiv, message);
    }

    function showCacheMessage() {
        showMessage(cacheMessage, 'Using cached result to reduce API usage', 3000);
    }

    // Sophistication level handling
    sophisticationSlider.addEventListener('input', function() {
        const value = this.value;
        sophisticationInput.value = sophisticationLevels[value - 1];
    });

    // Drag and Drop handlers
    dropZone.addEventListener('click', () => fileInput.click());

    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('dragover');
    });

    dropZone.addEventListener('dragleave', () => {
        dropZone.classList.remove('dragover');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('dragover');
        const file = e.dataTransfer.files[0];
        handleFileUpload(file);
    });

    // Allow dragging images (and other supported files) directly into the input text area
    inputText.addEventListener('dragover', (e) => {
        e.preventDefault();
        inputText.classList.add('dragover');
    });

    inputText.addEventListener('dragleave', () => {
        inputText.classList.remove('dragover');
    });

    inputText.addEventListener('drop', (e) => {
        if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
            e.preventDefault();
            inputText.classList.remove('dragover');
            handleFileUpload(e.dataTransfer.files[0]);
        } else {
            inputText.classList.remove('dragover');
        }
    });

    fileInput.addEventListener('change', (e) => {
        const file = e.target.files[0];
        handleFileUpload(file);
    });

    // Add file type validation
    async function handleFileUpload(file) {
        try {
            if (!file) {
                showError('Please select a file to upload');
                return;
            }

            const allowedTypes = ['.pdf', '.doc', '.docx', '.jpg', '.jpeg', '.png'];
            const fileExtension = '.' + file.name.split('.').pop().toLowerCase();

            if (!allowedTypes.includes(fileExtension)) {
                showError('File type not supported. Please upload PDF, Word documents, or images (JPG/PNG) only.');
                return;
            }

            if (file.size > 300 * 1024 * 1024) {
                showError('File is too large. Maximum file size is 300MB.');
                return;
            }

            const formData = new FormData();
            formData.append('file', file);

            loadingSpinner.style.display = 'block';
            const response = await fetch('/upload', {
                method: 'POST',
                body: formData
            });

            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }

            const data = await response.json();
            if (data.error) {
                showError(data.error);
                return;
            }

            // Update chunk state
            currentDocumentId = data.document_id;
            currentChunkNumber = data.current_chunk;
            totalChunks = data.total_chunks;

            // Clear both input and output areas before showing new content
            inputText.value = '';
            outputText.value = '';

            // Set only the current chunk in the input area
            inputText.value = data.text;

            // Update the chunk navigation display
            updateChunkNavigation();

            // Show success message with chunk information
            showMessage(document.getElementById('cacheMessage'),
                       `Document loaded successfully. Split into ${totalChunks} pages.`, 5000);

        } catch (error) {
            showError('Error uploading file. Please try again.');
            console.error('Upload error:', error);
        } finally {
            loadingSpinner.style.display = 'none';
            fileInput.value = '';
        }
    }

    // Create and insert navigation controls
    const navigationHtml = `
        <div class="navigation-controls d-flex justify-content-center align-items-center mb-4">
            <button id="prevChunkBtn" class="btn btn-secondary" disabled>Previous Page</button>
            <div class="d-flex align-items-center mx-3">
                <span class="me-2">Page</span>
                <input type="number" id="pageInput" class="form-control form-control-sm mx-2" style="width: 80px;" min="1" value="1">
                <span class="ms-2">of <span id="totalPages">1</span></span>
            </div>
            <button id="nextChunkBtn" class="btn btn-secondary" disabled>Next Page</button>
        </div>
    `;

    // Insert navigation before the row containing input/output sections
    const rowElement = document.querySelector('.row');
    rowElement.insertAdjacentHTML('beforebegin', navigationHtml);

    // Get navigation elements
    const pageInput = document.getElementById('pageInput');
    const prevBtn = document.getElementById('prevChunkBtn');
    const nextBtn = document.getElementById('nextChunkBtn');

    // Add page input handlers
    pageInput.addEventListener('change', handlePageChange);
    pageInput.addEventListener('keypress', handlePageKeypress);

    // Navigation event handlers
    async function handlePageChange() {
        let pageNum = parseInt(pageInput.value);
        if (isNaN(pageNum) || pageNum < 1) {
            pageNum = 1;
        } else if (pageNum > totalChunks) {
            pageNum = totalChunks;
        }
        pageInput.value = pageNum;
        if (pageNum !== currentChunkNumber) {
            await loadChunk(pageNum);
        }
    }

    async function handlePageKeypress(e) {
        if (e.key === 'Enter') {
            e.preventDefault();
            await handlePageChange();
            pageInput.blur();
        }
    }

    // Navigation button handlers
    prevBtn.addEventListener('click', async () => {
        if (currentChunkNumber > 1) {
            await loadChunk(currentChunkNumber - 1);
        }
    });

    nextBtn.addEventListener('click', async () => {
        if (currentChunkNumber < totalChunks) {
            await loadChunk(currentChunkNumber + 1);
        }
    });

    // Update navigation UI
    function updateChunkNavigation() {
        prevBtn.disabled = currentChunkNumber <= 1;
        nextBtn.disabled = currentChunkNumber >= totalChunks;
        pageInput.value = currentChunkNumber;
        pageInput.max = totalChunks;
        document.getElementById('totalPages').textContent = totalChunks;
    }


    // Add chunk state variables
    let currentDocumentId = null;
    let currentChunkNumber = 1;
    let totalChunks = 1;

    async function loadChunk(chunkNumber) {
        try {
            loadingSpinner.style.display = 'block';
            const response = await fetch('/get_chunk', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    document_id: currentDocumentId,
                    chunk_number: chunkNumber
                })
            });

            const data = await response.json();
            if (data.error) {
                showError(data.error);
                return false;
            }

            const chunk = data.chunk;

            // Clear both text areas before showing new content
            inputText.value = '';
            outputText.value = '';
            setPreviewNotice(Boolean(chunk.preview));

            // Update the text areas with the new chunk
            inputText.value = chunk.original_chunk;
            if (chunk.processed_chunk) {
                outputText.value = stripMarkdown(chunk.processed_chunk);
            }

            currentChunkNumber = chunk.chunk_number;
            totalChunks = data.total_chunks;
            updateChunkNavigation();
            return true;
        } catch (error) {
            showError('Error loading page. Please try again.');
            console.error('Chunk loading error:', error);
            return false;
        } finally {
            loadingSpinner.style.display = 'none';
        }
    }


    // Update process text function to handle chunks
    async function processText(action, authorStyle = '') {
        try {
            if (!inputText.value.trim()) {
                showError(isHomeworkMode()
                    ? 'Please enter a homework question or assignment'
                    : 'Please enter some text to process');
                return;
            }

            loadingSpinner.style.display = 'block';
            const sophisticationLevel = sophisticationInput.value || sophisticationLevels[sophisticationSlider.value - 1];
            const length = outputLength.value;
            const effectiveAction = isHomeworkMode() ? 'homework' : action;
            const customParameters = getCustomParameters();

            if (currentDocumentId && currentChunkNumber) {
                await streamToOutput('/process_chunk', {
                    document_id: currentDocumentId,
                    chunk_number: currentChunkNumber,
                    action: effectiveAction,
                    sophistication: sophisticationLevel,
                    length: length,
                    author_style: authorStyle,
                    custom_parameters: customParameters,
                    provider: getProvider()
                });
            } else {
                await streamToOutput('/process', {
                    text: inputText.value,
                    action: effectiveAction,
                    sophistication: sophisticationLevel,
                    length: length,
                    author_style: authorStyle,
                    custom_parameters: customParameters,
                    provider: getProvider()
                });
            }
        } catch (error) {
            showError(error.message || 'An error occurred. Please try again later.');
            console.error('Processing error:', error);
        } finally {
            loadingSpinner.style.display = 'none';
        }
    }

    async function sendChatMessage() {
        try {
            const message = chatInput.value;
            if (!message.trim()) {
                showError('Please enter a message');
                return;
            }

            loadingSpinner.style.display = 'block';

            const response = await fetch('/chat', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    message: message,
                    context: inputText.value,
                    provider: getProvider()
                })
            });

            const data = await response.json();

            if (data.error) {
                if (data.error.includes('rate limit') || data.error.includes('Rate limit')) {
                    showError('The system is currently busy. Please wait a moment before trying again.');
                } else {
                    showError(data.error);
                }
                return;
            }

            if (data.cached) {
                showCacheMessage();
            }

            chatOutput.value += `\nYou: ${message}\nAI: ${data.response}\n`;
            chatInput.value = '';

            // Auto-scroll to the bottom of chat
            chatOutput.scrollTop = chatOutput.scrollHeight;
        } catch (error) {
            showError('An error occurred while sending the message. Please try again later.');
        } finally {
            loadingSpinner.style.display = 'none';
        }
    }

    async function downloadText(source) {
        const humanized = source === 'humanized';
        const text = humanized ? document.getElementById('humanizedText').value : outputText.value;
        if (!text.trim()) {
            showError('No text to download');
            return;
        }

        const fileFormat = document.getElementById(humanized ? 'humanizedDownloadFormat' : 'downloadFormat').value;
        const outputType = humanized ? 'humanized' : (isHomeworkMode() ? 'homework' : 'rewrite');

        try {
            const response = await fetch('/download', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    text,
                    format: fileFormat,
                    output_type: outputType
                })
            });

            if (!response.ok) {
                let message = 'Unable to create the download';
                try {
                    const data = await response.json();
                    if (data.error) message = data.error;
                } catch (e) { /* ignore non-JSON errors */ }
                throw new Error(message);
            }

            const blob = await response.blob();
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `${{homework: 'homework_answer', humanized: 'humanized_output'}[outputType] || 'rewrite_output'}.${fileFormat}`;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(url);
        } catch (error) {
            showError(error.message || 'Unable to download the output');
        }
    }

    // Add extract text functionality
    async function extractTextFromImage() {
        try {
            if (!inputText.value.trim()) {
                showError('Please upload an image first');
                return;
            }

            loadingSpinner.style.display = 'block';

            const response = await fetch('/extract_text', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    image_data: inputText.value
                })
            });

            const data = await response.json();

            if (data.error) {
                showError(data.error);
                return;
            }

            outputText.value = data.text;
        } catch (error) {
            showError('Error extracting text from image. Please try again.');
            console.error('Extract text error:', error);
        } finally {
            loadingSpinner.style.display = 'none';
        }
    }


    // Event Listeners
    document.getElementById('rewriteBtn').addEventListener('click', () => processText('rewrite'));
    homeworkSubmitBtn.addEventListener('click', () => processText('homework'));
    document.getElementById('summarizeBtn').addEventListener('click', () => processText('summarize'));
    document.getElementById('expandBtn').addEventListener('click', () => processText('expand'));
    document.getElementById('downloadBtn').addEventListener('click', () => downloadText('output'));
    document.getElementById('downloadHumanizedBtn').addEventListener('click', () => downloadText('humanized'));
    document.getElementById('sendChatBtn').addEventListener('click', sendChatMessage);
    document.getElementById('extractTextBtn').addEventListener('click', extractTextFromImage);

    inputText.addEventListener('keydown', function(e) {
        if (isHomeworkMode() && e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
            e.preventDefault();
            processText('homework');
        }
    });

    homeworkParameters.addEventListener('keydown', function(e) {
        if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
            e.preventDefault();
            processText('homework');
        }
    });

    chatInput.addEventListener('keypress', function(e) {
        if (e.key === 'Enter') {
            sendChatMessage();
        }
    });

    document.getElementById('quickRewriteBtn').addEventListener('click', async function() {
        if (!inputText.value.trim()) {
            showError(isHomeworkMode()
                ? 'Please enter a homework question or assignment'
                : 'Please enter some text to process');
            return;
        }

        const educationLevel = document.getElementById('educationLevel').value;
        const inputLength = inputText.value.split(/\s+/).length; // Count words in input

        let sophisticationLevel;
        switch(educationLevel) {
            case '15year':
                sophisticationLevel = '15-year-old high school student';
                break;
            case 'college':
                sophisticationLevel = 'college graduate from a good university';
                break;
            case 'masters':
                sophisticationLevel = "master's degree holder";
                break;
            case 'phd':
                sophisticationLevel = 'PhD level expert';
                break;
        }

        try {
            loadingSpinner.style.display = 'block';

            if (isHomeworkMode()) {
                const isChunk = currentDocumentId && currentChunkNumber;
                await streamToOutput(isChunk ? '/process_chunk' : '/process', {
                    ...(isChunk ? {
                        document_id: currentDocumentId,
                        chunk_number: currentChunkNumber
                    } : {
                        text: inputText.value
                    }),
                    action: 'homework',
                    sophistication: sophisticationLevel,
                    length: outputLength.value,
                    custom_parameters: getCustomParameters(),
                    provider: getProvider()
                });
            } else {
                await streamToOutput('/process', {
                    text: inputText.value,
                    action: 'rewrite',
                    sophistication: sophisticationLevel,
                    length: `approximately ${inputLength} words`,
                    maintain_length: true,
                    custom_parameters: getCustomParameters(),
                    provider: getProvider()
                });
            }
        } catch (error) {
            const msg = error.message || '';
            if (msg.includes('rate limit') || msg.includes('Rate limit')) {
                showError('The system is currently busy. Please wait a moment before trying again.');
            } else {
                showError(msg || 'An error occurred while processing the text. Please try again later.');
            }
        } finally {
            loadingSpinner.style.display = 'none';
        }
    });

    // Add author style rewrite functionality
    const authorStyleInput = document.getElementById('authorStyle');
    const styleRewriteBtn = document.getElementById('styleRewriteBtn');

    function handleStyleRewrite() {
        const authorStyle = authorStyleInput.value.trim();
        if (!authorStyle) {
            showError('Please enter an author name');
            return;
        }

        try {
            loadingSpinner.style.display = 'block';

            // If we have an active document, use process_chunk
            const isChunk = currentDocumentId && currentChunkNumber;
            const url = isChunk ? '/process_chunk' : '/process';
            const homework = isHomeworkMode();
            const sophisticationLevel = sophisticationInput.value || sophisticationLevels[sophisticationSlider.value - 1];
            const payload = isChunk ? {
                document_id: currentDocumentId,
                chunk_number: currentChunkNumber,
                action: homework ? 'homework' : 'rewrite',
                author_style: authorStyle,
                sophistication: homework ? sophisticationLevel : '',
                length: homework ? outputLength.value : '',
                custom_parameters: getCustomParameters(),
                provider: getProvider()
            } : {
                text: inputText.value,
                action: homework ? 'homework' : 'rewrite',
                author_style: authorStyle,
                sophistication: homework ? sophisticationLevel : '',
                length: homework ? outputLength.value : '',
                custom_parameters: getCustomParameters(),
                provider: getProvider()
            };

            streamToOutput(url, payload)
                .catch(error => {
                    showError(error.message || 'An error occurred while processing the text. Please try again later.');
                    console.error('Style rewrite error:', error);
                })
                .finally(() => {
                    loadingSpinner.style.display = 'none';
                });
        } catch (error) {
            showError('An error occurred. Please try again later.');
            console.error('Style rewrite error:', error);
            loadingSpinner.style.display = 'none';
        }
    }

    authorStyleInput.addEventListener('keypress', function(e) {
        if (e.key === 'Enter') {
            handleStyleRewrite();
        }
    });

    styleRewriteBtn.addEventListener('click', handleStyleRewrite);

    document.getElementById('customInstructionsBtn').addEventListener('click', () => {
        if (!customInstructions.value.trim()) {
            showError('Please enter custom instructions');
            return;
        }
        processText('rewrite');
    });
});