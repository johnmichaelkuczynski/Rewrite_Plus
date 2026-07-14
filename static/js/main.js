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

    function getProvider() {
        return providerSelect ? providerSelect.value : 'anthropic';
    }

    // Logout handling
    const logoutBtn = document.getElementById('logoutBtn');
    if (logoutBtn) {
        logoutBtn.addEventListener('click', async function() {
            try {
                await fetch('/api/auth/logout', { method: 'POST' });
            } catch (e) {
                console.error('Logout error:', e);
            }
            window.location.reload();
        });
    }

    // Show a friendly message if Google login failed
    if (new URLSearchParams(window.location.search).get('error') === 'auth_failed') {
        setTimeout(() => {
            const errorDiv = document.getElementById('errorMessage');
            errorDiv.textContent = 'Google sign-in failed. Please try again.';
            errorDiv.style.display = 'block';
            errorDiv.classList.add('show');
            setTimeout(() => {
                errorDiv.classList.remove('show');
                errorDiv.style.display = 'none';
            }, 5000);
        }, 100);
        window.history.replaceState({}, '', '/');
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
        outputText.focus();
    });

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

            // Update the text areas with the new chunk
            inputText.value = chunk.original_chunk;
            if (chunk.processed_chunk) {
                outputText.value = chunk.processed_chunk;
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
                showError('Please enter some text to process');
                return;
            }

            loadingSpinner.style.display = 'block';
            const sophisticationLevel = sophisticationInput.value || sophisticationLevels[sophisticationSlider.value - 1];
            const length = outputLength.value;

            const response = await fetch('/process_chunk', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    document_id: currentDocumentId,
                    chunk_number: currentChunkNumber,
                    action: action,
                    sophistication: sophisticationLevel,
                    length: length,
                    author_style: authorStyle,
                    provider: getProvider()
                })
            });

            const data = await response.json();
            if (data.error) {
                showError(data.error);
                return;
            }

            if (data.cached) {
                showCacheMessage();
            }

            outputText.value = data.chunk.processed_chunk;
        } catch (error) {
            showError('An error occurred. Please try again later.');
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

    function downloadText() {
        const text = outputText.value;
        if (!text.trim()) {
            showError('No text to download');
            return;
        }
        const blob = new Blob([text], { type: 'text/plain' });
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = 'processed_text.txt';
        a.click();
        window.URL.revokeObjectURL(url);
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
    document.getElementById('summarizeBtn').addEventListener('click', () => processText('summarize'));
    document.getElementById('expandBtn').addEventListener('click', () => processText('expand'));
    document.getElementById('downloadBtn').addEventListener('click', downloadText);
    document.getElementById('sendChatBtn').addEventListener('click', sendChatMessage);
    document.getElementById('extractTextBtn').addEventListener('click', extractTextFromImage);

    chatInput.addEventListener('keypress', function(e) {
        if (e.key === 'Enter') {
            sendChatMessage();
        }
    });

    document.getElementById('quickRewriteBtn').addEventListener('click', async function() {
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

            const response = await fetch('/process', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    text: inputText.value,
                    action: 'rewrite',
                    sophistication: sophisticationLevel,
                    length: `approximately ${inputLength} words`,
                    maintain_length: true,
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

            outputText.value = data.result;
        } catch (error) {
            showError('An error occurred while processing the text. Please try again later.');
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
            if (currentDocumentId && currentChunkNumber) {
                fetch('/process_chunk', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        document_id: currentDocumentId,
                        chunk_number: currentChunkNumber,
                        action: 'rewrite',
                        author_style: authorStyle,
                        sophistication: '',
                        length: '',
                        provider: getProvider()
                    })
                })
                .then(response => response.json())
                .then(data => {
                    if (data.error) {
                        showError(data.error);
                        return;
                    }
                    if (data.cached) {
                        showCacheMessage();
                    }
                    outputText.value = data.chunk.processed_chunk;
                })
                .catch(error => {
                    showError('An error occurred while processing the text. Please try again later.');
                    console.error('Style rewrite error:', error);
                })
                .finally(() => {
                    loadingSpinner.style.display = 'none';
                });
            } else {
                // Use regular process endpoint for direct text input
                fetch('/process', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        text: inputText.value,
                        action: 'rewrite',
                        author_style: authorStyle,
                        sophistication: '',
                        length: '',
                        provider: getProvider()
                    })
                })
                .then(response => response.json())
                .then(data => {
                    if (data.error) {
                        showError(data.error);
                        return;
                    }
                    if (data.cached) {
                        showCacheMessage();
                    }
                    outputText.value = data.result;
                })
                .catch(error => {
                    showError('An error occurred while processing the text. Please try again later.');
                    console.error('Style rewrite error:', error);
                })
                .finally(() => {
                    loadingSpinner.style.display = 'none';
                });
            }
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
});