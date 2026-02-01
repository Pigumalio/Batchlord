// Mesh Conversion Hub - Frontend JavaScript
// Handles UI interactions, SSE progress tracking, and config management

let currentConfig = null;
let currentEventSource = null;
let isConverting = false;

// ============================================================================
// INITIALIZATION
// ============================================================================

document.addEventListener('DOMContentLoaded', () => {
    loadConfig();
});

// ============================================================================
// CONFIG MANAGEMENT
// ============================================================================

async function loadConfig() {
    try {
        const response = await fetch('/api/config');
        const config = await response.json();
        currentConfig = config;
        console.log('Config loaded:', config);
    } catch (error) {
        console.error('Failed to load config:', error);
        alert('Failed to load configuration');
    }
}

function openConfig() {
    if (!currentConfig) {
        alert('Configuration not loaded');
        return;
    }

    // Populate form
    document.getElementById('pskInput').value = currentConfig.paths.psk_input || '';
    document.getElementById('fbxInput').value = currentConfig.paths.fbx_input || currentConfig.paths.psk_input || '';
    document.getElementById('nrInput').value = currentConfig.paths.nr_input || '';
    document.getElementById('glbInput').value = currentConfig.paths.glb_input || '';
    document.getElementById('outputPath').value = currentConfig.paths.output || '';
    document.getElementById('skipIfExists').checked = currentConfig.skip_if_exists !== false;

    // Show modal
    document.getElementById('configModal').style.display = 'flex';
}

function closeConfig() {
    document.getElementById('configModal').style.display = 'none';
}

async function saveConfig() {
    try {
        const newConfig = {
            paths: {
                psk_input: document.getElementById('pskInput').value,
                fbx_input: document.getElementById('fbxInput').value,
                nr_input: document.getElementById('nrInput').value,
                glb_input: document.getElementById('glbInput').value,
                output: document.getElementById('outputPath').value
            },
            skip_if_exists: document.getElementById('skipIfExists').checked,
            validation_thresholds: currentConfig.validation_thresholds || {
                min_edge_length: 0.001,
                max_aspect_ratio: 30,
                min_triangle_area: 0.01
            }
        };

        const response = await fetch('/api/config', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(newConfig)
        });

        const result = await response.json();

        if (result.success) {
            currentConfig = newConfig;
            closeConfig();
            alert('Configuration saved successfully!');
        } else {
            alert('Failed to save configuration: ' + result.message);
        }
    } catch (error) {
        console.error('Failed to save config:', error);
        alert('Failed to save configuration');
    }
}

// ============================================================================
// CONVERSION MANAGEMENT
// ============================================================================

function showFbxOptions() {
    if (isConverting) {
        alert('A conversion is already in progress');
        return;
    }
    document.getElementById('fbxModal').style.display = 'flex';
}

function closeFbxOptions() {
    document.getElementById('fbxModal').style.display = 'none';
}

function showNrOptions() {
    if (isConverting) {
        alert('A conversion is already in progress');
        return;
    }
    document.getElementById('nrModal').style.display = 'flex';
}

function closeNrOptions() {
    document.getElementById('nrModal').style.display = 'none';
}

async function startConversion(converterType, outputFormat = null) {
    if (isConverting) {
        alert('A conversion is already in progress');
        return;
    }

    // Close modals
    closeFbxOptions();
    closeNrOptions();

    // Disable buttons
    isConverting = true;
    disableButtons(true);

    // Show progress section
    document.getElementById('progressSection').style.display = 'block';
    document.getElementById('logSection').style.display = 'block';
    updateProgress(0, 0, 'Starting conversion...');

    try {
        // Start conversion
        const requestBody = outputFormat ? { output_format: outputFormat } : {};

        const response = await fetch(`/api/convert/${converterType}`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(requestBody)
        });

        const result = await response.json();

        if (!result.success) {
            appendLog('Error: ' + result.message, 'error');
            isConverting = false;
            disableButtons(false);
            return;
        }

        // Connect to progress stream
        connectToProgressStream(result.job_id);

    } catch (error) {
        console.error('Conversion error:', error);
        appendLog('Error starting conversion: ' + error.message, 'error');
        isConverting = false;
        disableButtons(false);
    }
}

function connectToProgressStream(jobId) {
    // Close existing connection
    if (currentEventSource) {
        currentEventSource.close();
    }

    // Create new SSE connection
    currentEventSource = new EventSource(`/api/progress/${jobId}`);

    currentEventSource.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);

            if (data.status === 'completed') {
                // Conversion complete
                appendLog('✓ Conversion completed!', 'success');

                if (data.data) {
                    const { success, failed, skipped, message } = data.data;
                    appendLog(`Success: ${success} | Failed: ${failed} | Skipped: ${skipped}`, 'success');

                    if (message) {
                        appendLog(message);
                    }
                }

                currentEventSource.close();
                isConverting = false;
                disableButtons(false);

            } else if (data.status === 'failed') {
                // Conversion failed
                appendLog('✗ Conversion failed: ' + (data.error || 'Unknown error'), 'error');
                currentEventSource.close();
                isConverting = false;
                disableButtons(false);

            } else if (data.message) {
                // Progress update
                const percent = data.percent || 0;
                updateProgress(data.current, data.total, data.message);
                appendLog(data.message);
            }
        } catch (error) {
            console.error('Error parsing SSE message:', error);
        }
    };

    currentEventSource.onerror = (error) => {
        console.error('SSE error:', error);
        appendLog('Connection error - check console', 'error');
        currentEventSource.close();
        isConverting = false;
        disableButtons(false);
    };
}

function disableButtons(disabled) {
    const buttons = document.querySelectorAll('.btn');
    buttons.forEach(btn => {
        btn.disabled = disabled;
    });
}

// ============================================================================
// PROGRESS & LOG DISPLAY
// ============================================================================

function updateProgress(current, total, message) {
    const percent = total > 0 ? Math.round((current / total) * 100) : 0;

    document.getElementById('progressLabel').textContent = `Progress: ${percent}% (${current}/${total})`;
    document.getElementById('progressBar').style.width = percent + '%';
}

function appendLog(message, type = '') {
    const logOutput = document.getElementById('logOutput');
    const entry = document.createElement('div');
    entry.className = 'log-entry' + (type ? ' ' + type : '');

    const timestamp = new Date().toLocaleTimeString();
    entry.textContent = `[${timestamp}] ${message}`;

    logOutput.appendChild(entry);

    // Auto-scroll to bottom
    logOutput.scrollTop = logOutput.scrollHeight;
}

function clearLog() {
    document.getElementById('logOutput').innerHTML = '';
}

function downloadLog() {
    // Get all log entries
    const logOutput = document.getElementById('logOutput');
    const logEntries = logOutput.querySelectorAll('.log-entry');

    if (logEntries.length === 0) {
        alert('No log entries to download');
        return;
    }

    // Build log text
    let logText = 'Mesh Conversion Hub - Log Export\n';
    logText += '=' .repeat(60) + '\n';
    logText += 'Exported: ' + new Date().toLocaleString() + '\n';
    logText += '=' .repeat(60) + '\n\n';

    logEntries.forEach(entry => {
        logText += entry.textContent + '\n';
    });

    // Create download
    const blob = new Blob([logText], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;

    // Generate filename with timestamp
    const timestamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, -5);
    a.download = `mesh-hub-log-${timestamp}.txt`;

    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}

// ============================================================================
// UTILITY FUNCTIONS
// ============================================================================

async function openOutputFolder() {
    try {
        const response = await fetch('/api/open-folder', {
            method: 'POST'
        });

        const result = await response.json();

        if (!result.success) {
            alert('Failed to open folder: ' + result.message);
        }
    } catch (error) {
        console.error('Failed to open folder:', error);
        alert('Failed to open output folder');
    }
}

// ============================================================================
// KEYBOARD SHORTCUTS
// ============================================================================

document.addEventListener('keydown', (event) => {
    // ESC to close modals
    if (event.key === 'Escape') {
        closeConfig();
        closeFbxOptions();
        closeNrOptions();
    }
});

// Close modals when clicking outside
document.querySelectorAll('.modal').forEach(modal => {
    modal.addEventListener('click', (event) => {
        if (event.target === modal) {
            closeConfig();
            closeFbxOptions();
            closeNrOptions();
        }
    });
});
