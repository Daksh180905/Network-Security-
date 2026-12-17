(() => {
    const fileInput = document.getElementById('datasetFile');
    const uploadZone = document.getElementById('uploadZone');
    const selectedFile = document.getElementById('selectedFile');
    const uploadForm = document.getElementById('uploadForm');
    const analyzeButton = document.getElementById('analyzeButton');
    const testButton = document.getElementById('testButton');

    if (fileInput && uploadZone && selectedFile) {
        const showFile = (file) => {
            if (!file) {
                selectedFile.textContent = '';
                selectedFile.classList.remove('is-visible');
                return;
            }
            selectedFile.textContent = `Selected: ${file.name}`;
            selectedFile.classList.add('is-visible');
        };

        fileInput.addEventListener('change', () => showFile(fileInput.files[0]));

        ['dragenter', 'dragover'].forEach((eventName) => {
            uploadZone.addEventListener(eventName, (event) => {
                event.preventDefault();
                uploadZone.classList.add('is-dragging');
            });
        });
        ['dragleave', 'drop'].forEach((eventName) => {
            uploadZone.addEventListener(eventName, (event) => {
                event.preventDefault();
                uploadZone.classList.remove('is-dragging');
            });
        });
        uploadZone.addEventListener('drop', (event) => {
            const [file] = event.dataTransfer.files;
            if (file && /\.csv$/i.test(file.name)) {
                fileInput.files = event.dataTransfer.files;
                showFile(file);
            } else if (file) {
                fileInput.setCustomValidity('Please choose a CSV file.');
                fileInput.reportValidity();
                fileInput.setCustomValidity('');
            }
        });
    }

    if (uploadForm && analyzeButton && fileInput) {
        uploadForm.addEventListener('submit', async (event) => {
            event.preventDefault();
            const file = fileInput.files[0];
            if (!file || !/\.csv$/i.test(file.name)) {
                fileInput.setCustomValidity('Please choose a CSV file.');
                fileInput.reportValidity();
                fileInput.setCustomValidity('');
                return;
            }
            analyzeButton.classList.add('is-loading');
            analyzeButton.disabled = true;

            const formData = new FormData();
            formData.append('file', file, file.name);

            try {
                const response = await fetch(uploadForm.action, {
                    method: 'POST',
                    body: formData,
                });
                if (!response.ok) {
                    let message = 'Prediction could not be completed.';
                    try {
                        const payload = await response.json();
                        message = payload.detail || message;
                    } catch (_) {}
                    window.alert(message);
                    return;
                }
                document.open();
                document.write(await response.text());
                document.close();
            } catch (_) {
                window.alert('Could not connect to the prediction service.');
            } finally {
                analyzeButton.classList.remove('is-loading');
                analyzeButton.disabled = false;
            }
        });
    }

    if (testButton && fileInput && uploadForm) {
        testButton.addEventListener('click', async () => {
            testButton.classList.add('is-loading');
            testButton.disabled = true;
            try {
                const trainingResponse = await fetch('/train');
                if (!trainingResponse.ok) {
                    let message = `Model training failed (${trainingResponse.status}).`;
                    try {
                        const payload = await trainingResponse.json();
                        message = payload.detail || message;
                    } catch (_) {}
                    throw new Error(message);
                }

                if (!fileInput.files.length) {
                    const sampleResponse = await fetch('/test-dataset');
                    if (!sampleResponse.ok) {
                        throw new Error('Could not load the sample CSV.');
                    }
                    const blob = await sampleResponse.blob();
                    const file = new File([blob], 'phishing-test.csv', { type: 'text/csv' });
                    const transfer = new DataTransfer();
                    transfer.items.add(file);
                    fileInput.files = transfer.files;
                    fileInput.dispatchEvent(new Event('change', { bubbles: true }));
                }

                uploadForm.requestSubmit(analyzeButton);
            } catch (error) {
                window.alert(error.message || 'Could not prepare the model and test CSV.');
            } finally {
                testButton.classList.remove('is-loading');
                testButton.disabled = false;
            }
        });
    }

    document.querySelectorAll('.prediction-table-wrap table').forEach((table) => {
        const headerCells = Array.from(table.querySelectorAll('thead th'));
        const predictionIndex = headerCells.findIndex((cell) => cell.textContent.trim() === 'predicted_column');
        if (predictionIndex === -1) return;
        headerCells[predictionIndex].classList.add('predicted-cell');
        table.querySelectorAll('tbody tr').forEach((row) => {
            if (row.cells[predictionIndex]) row.cells[predictionIndex].classList.add('predicted-cell');
        });
    });
})();
