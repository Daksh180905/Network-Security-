(() => {
    const dataElement = document.getElementById('evaluation-data');
    if (!dataElement || !window.Chart) return;
    const data = JSON.parse(dataElement.textContent);

    Chart.defaults.color = '#91a1b9';
    Chart.defaults.font.family = "'DM Sans', sans-serif";

    const metricsCanvas = document.getElementById('modelMetricsChart');
    if (metricsCanvas) {
        new Chart(metricsCanvas, {
            type: 'bar',
            data: {
                labels: ['Accuracy', 'Precision', 'Recall', 'F1-score', 'ROC-AUC'],
                datasets: [{
                    data: [data.accuracy, data.precision, data.recall, data.f1, data.roc_auc],
                    backgroundColor: ['#4387ff', '#45d9ef', '#46d6b1', '#9c87ff', '#ffb86b'],
                    borderRadius: 7,
                    maxBarThickness: 42,
                }],
            },
            options: {
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    x: { grid: { display: false }, border: { display: false } },
                    y: { min: 0, max: 1, ticks: { stepSize: .2 }, grid: { color: 'rgba(145,161,185,.12)' }, border: { display: false } },
                },
            },
        });
    }

    const rocCanvas = document.getElementById('rocCurveChart');
    if (rocCanvas) {
        const points = data.roc_curve.false_positive_rate.map((x, index) => ({
            x,
            y: data.roc_curve.true_positive_rate[index],
        }));
        new Chart(rocCanvas, {
            type: 'line',
            data: {
                datasets: [
                    {
                        label: `ROC (AUC ${data.roc_auc.toFixed(3)})`,
                        data: points,
                        borderColor: '#4bd8ee',
                        backgroundColor: 'rgba(75,216,238,.1)',
                        fill: true,
                        pointRadius: 0,
                        borderWidth: 2,
                        tension: 0,
                    },
                    {
                        label: 'Chance',
                        data: [{ x: 0, y: 0 }, { x: 1, y: 1 }],
                        borderColor: 'rgba(145,161,185,.45)',
                        borderDash: [5, 5],
                        pointRadius: 0,
                        borderWidth: 1,
                    },
                ],
            },
            options: {
                maintainAspectRatio: false,
                parsing: false,
                plugins: { legend: { labels: { usePointStyle: true } } },
                scales: {
                    x: { type: 'linear', min: 0, max: 1, title: { display: true, text: 'False positive rate' }, grid: { color: 'rgba(145,161,185,.12)' }, border: { display: false } },
                    y: { min: 0, max: 1, title: { display: true, text: 'True positive rate' }, grid: { color: 'rgba(145,161,185,.12)' }, border: { display: false } },
                },
            },
        });
    }
})();
