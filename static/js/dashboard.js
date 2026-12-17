(() => {
    const dataElement = document.getElementById('dashboard-data');
    if (!dataElement || !window.Chart) return;
    const data = JSON.parse(dataElement.textContent);

    Chart.defaults.color = '#91a1b9';
    Chart.defaults.font.family = "'DM Sans', sans-serif";

    const doughnut = document.getElementById('predictionMixChart');
    if (doughnut) {
        new Chart(doughnut, {
            type: 'doughnut',
            data: {
                labels: ['Phishing', 'Legitimate'],
                datasets: [{
                    data: [data.phishing, data.legitimate],
                    backgroundColor: ['#ff6c86', '#42d8bc'],
                    borderColor: '#0b1727',
                    borderWidth: 5,
                    hoverOffset: 8,
                }],
            },
            options: {
                maintainAspectRatio: false,
                cutout: '72%',
                plugins: {
                    legend: { position: 'bottom', labels: { usePointStyle: true, padding: 22 } },
                },
            },
        });
    }

    const stats = document.getElementById('predictionStatsChart');
    if (stats) {
        new Chart(stats, {
            type: 'bar',
            data: {
                labels: ['URLs analyzed', 'Phishing', 'Legitimate'],
                datasets: [{
                    data: [data.total, data.phishing, data.legitimate],
                    backgroundColor: ['#4387ff', '#ff6c86', '#42d8bc'],
                    borderRadius: 8,
                    maxBarThickness: 54,
                }],
            },
            options: {
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    x: { grid: { display: false }, border: { display: false } },
                    y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: 'rgba(145,161,185,.12)' }, border: { display: false } },
                },
            },
        });
    }

    const history = document.getElementById('predictionHistoryChart');
    if (history) {
        new Chart(history, {
            type: 'line',
            data: {
                labels: data.history_timestamps.map((timestamp) => new Date(timestamp).toLocaleString()),
                datasets: [{
                    label: 'Records analyzed',
                    data: data.history_records,
                    borderColor: '#4bd8ee',
                    backgroundColor: 'rgba(75,216,238,.12)',
                    fill: true,
                    tension: .35,
                    pointRadius: 3,
                    pointBackgroundColor: '#68dbff',
                }],
            },
            options: {
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    x: { grid: { display: false }, border: { display: false } },
                    y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: 'rgba(145,161,185,.12)' }, border: { display: false } },
                },
            },
        });
    }
})();
