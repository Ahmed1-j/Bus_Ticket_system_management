const appShell = document.getElementById('appShell');
const sidebarToggle = document.getElementById('sidebarToggle');
const sidebarBackdrop = document.getElementById('sidebarBackdrop');
const themeToggle = document.getElementById('themeToggle');
const isMobileLayout = () => window.innerWidth <= 760;

function setSidebarOpen(open) {
  appShell.classList.toggle('sidebar-open', open);
  sidebarToggle?.setAttribute('aria-expanded', String(open));
}

if (appShell && sidebarToggle) {
  const savedSidebarState = localStorage.getItem('routebook-sidebar-collapsed') === 'true';
  if (!isMobileLayout() && savedSidebarState) {
    appShell.classList.add('sidebar-collapsed');
  }
  sidebarToggle.setAttribute('aria-expanded', String(!appShell.classList.contains('sidebar-collapsed')));

  sidebarToggle.addEventListener('click', () => {
    if (isMobileLayout()) {
      setSidebarOpen(!appShell.classList.contains('sidebar-open'));
      return;
    }
    const collapsed = appShell.classList.toggle('sidebar-collapsed');
    sidebarToggle.setAttribute('aria-expanded', String(!collapsed));
    localStorage.setItem('routebook-sidebar-collapsed', String(collapsed));
  });

  sidebarBackdrop?.addEventListener('click', () => setSidebarOpen(false));
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') setSidebarOpen(false);
  });
  window.addEventListener('resize', () => {
    setSidebarOpen(false);
    if (isMobileLayout()) appShell.classList.remove('sidebar-collapsed');
    else if (localStorage.getItem('routebook-sidebar-collapsed') === 'true') appShell.classList.add('sidebar-collapsed');
  });
}

function applyTheme(theme) {
  const resolvedTheme = theme === 'system'
    ? (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')
    : theme;
  document.documentElement.dataset.theme = resolvedTheme;
  localStorage.setItem('routebook-theme', theme);
  const icon = themeToggle?.querySelector('i');
  if (icon) icon.className = resolvedTheme === 'dark' ? 'bi bi-sun' : 'bi bi-moon-stars';
  document.querySelectorAll('[data-set-theme]').forEach((button) => {
    button.classList.toggle('active', button.dataset.setTheme === theme);
  });
}

if (themeToggle) {
  applyTheme(localStorage.getItem('routebook-theme') || 'light');
  themeToggle.addEventListener('click', () => {
    const nextTheme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    applyTheme(nextTheme);
  });
} else {
  document.documentElement.dataset.theme = localStorage.getItem('routebook-theme') || 'light';
}

document.querySelectorAll('[data-set-theme]').forEach((button) => {
  button.addEventListener('click', () => applyTheme(button.dataset.setTheme));
});

const systemThemePreference = window.matchMedia('(prefers-color-scheme: dark)');
systemThemePreference.addEventListener('change', () => {
  if (localStorage.getItem('routebook-theme') === 'system') applyTheme('system');
});

document.querySelectorAll('[data-seat-number]').forEach((seat) => {
  seat.addEventListener('click', () => {
    const seatSelect = document.getElementById('id_seat_number');
    if (!seatSelect) return;
    document.querySelectorAll('[data-seat-number]').forEach((item) => item.classList.remove('seat-selected'));
    seat.classList.add('seat-selected');
    seatSelect.value = seat.dataset.seatNumber;
    seatSelect.dispatchEvent(new Event('change', { bubbles: true }));
    seatSelect.focus({ preventScroll: true });
  });
});

document.querySelectorAll('[data-confirm]').forEach((button) => {
  button.addEventListener('click', (event) => {
    if (!window.confirm(button.dataset.confirm)) event.preventDefault();
  });
});

document.querySelectorAll('form[method="post"]').forEach((form) => {
  form.addEventListener('submit', () => {
    const submitButton = form.querySelector('button[type="submit"]');
    if (!submitButton || submitButton.disabled) return;
    submitButton.disabled = true;
    submitButton.setAttribute('aria-busy', 'true');
    submitButton.innerHTML = '<span class="loading-indicator" aria-hidden="true"></span><span>Processing</span>';
  });
});

const counters = document.querySelectorAll('.count-up[data-count]');
if ('IntersectionObserver' in window) {
  const countObserver = new IntersectionObserver((entries, observer) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      const element = entry.target;
      const target = Number(element.dataset.count || 0);
      const decimals = Number(element.dataset.decimals || 0);
      const started = performance.now();
      const duration = 650;
      const animate = (now) => {
        const progress = Math.min((now - started) / duration, 1);
        const eased = 1 - (1 - progress) ** 3;
        element.textContent = (target * eased).toLocaleString(undefined, {
          minimumFractionDigits: decimals,
          maximumFractionDigits: decimals,
        });
        if (progress < 1) requestAnimationFrame(animate);
      };
      requestAnimationFrame(animate);
      observer.unobserve(element);
    });
  }, { threshold: 0.4 });
  counters.forEach((counter) => countObserver.observe(counter));
}

function chartColors() {
  const styles = getComputedStyle(document.documentElement);
  return {
    ink: styles.getPropertyValue('--ink').trim(),
    muted: styles.getPropertyValue('--muted').trim(),
    line: styles.getPropertyValue('--line').trim(),
    green: styles.getPropertyValue('--copper').trim(),
    coral: styles.getPropertyValue('--olive').trim(),
  };
}

function makeLineChart(canvasId, labels, datasets, colors) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || !window.Chart) return;
  new Chart(canvas, {
    type: 'line',
    data: {
      labels,
      datasets: datasets.map((dataset, index) => ({
        ...dataset,
        borderColor: index === 0 ? colors.green : colors.coral,
        backgroundColor: index === 0 ? 'rgba(183, 95, 64, .11)' : 'rgba(101, 113, 90, .10)',
        borderWidth: 2,
        pointRadius: 3,
        pointHoverRadius: 5,
        tension: .34,
        fill: index === 0,
      })),
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 650, easing: 'easeOutQuart' },
      plugins: {
        legend: { display: datasets.length > 1, labels: { color: colors.muted, usePointStyle: true, boxWidth: 7 } },
      },
      scales: {
        x: { grid: { display: false }, ticks: { color: colors.muted, maxRotation: 0, autoSkip: true } },
        y: { beginAtZero: true, grid: { color: colors.line }, ticks: { color: colors.muted, precision: 0 } },
      },
    },
  });
}

function makeBarChart(canvasId, labels, values, colors, horizontal = false, suffix = '') {
  const canvas = document.getElementById(canvasId);
  if (!canvas || !window.Chart) return;
  new Chart(canvas, {
    type: 'bar',
    data: {
      labels,
      datasets: [{
        data: values,
        backgroundColor: labels.map((_, index) => index % 2 ? colors.coral : colors.green),
        borderRadius: 5,
        maxBarThickness: 28,
      }],
    },
    options: {
      indexAxis: horizontal ? 'y' : 'x',
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 650, easing: 'easeOutQuart' },
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { display: horizontal, color: colors.line }, ticks: { color: colors.muted, callback: (value) => `${value}${horizontal ? suffix : ''}` } },
        y: { grid: { display: !horizontal, color: colors.line }, ticks: { color: colors.muted, precision: 0, callback: (value) => `${value}${horizontal ? '' : suffix}` }, beginAtZero: true },
      },
    },
  });
}

function makeDoughnutChart(canvasId, labels, values, colors) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || !window.Chart) return;
  new Chart(canvas, {
    type: 'doughnut',
    data: {
      labels,
      datasets: [{ data: values, backgroundColor: [colors.green, colors.coral], borderWidth: 0, hoverOffset: 5 }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: '67%',
      animation: { duration: 650 },
      plugins: { legend: { position: 'bottom', labels: { color: colors.muted, usePointStyle: true, padding: 18 } } },
    },
  });
}

const dashboardPayload = document.getElementById('dashboard-chart-data');
if (dashboardPayload && window.Chart) {
  const data = JSON.parse(dashboardPayload.textContent);
  const colors = chartColors();
  makeLineChart('bookingTrendChart', data.dailyLabels, [{ label: 'Bookings', data: data.dailyBookings }], colors);
  makeLineChart('monthlyBookingChart', data.monthLabels, [{ label: 'Bookings', data: data.monthBookings }], colors);
  makeLineChart('revenueTrendChart', data.dailyLabels, [{ label: 'Net recorded', data: data.dailyRevenue }], colors);
  makeBarChart('popularRoutesChart', data.routeLabels, data.routeBookings, colors, true);
  makeBarChart('busOccupancyChart', data.busLabels, data.busOccupancy, colors, false, '%');
  makeDoughnutChart('bookingStatusChart', data.statusLabels, data.statusCounts, colors);
}

const reportPayload = document.getElementById('reports-chart-data');
if (reportPayload && window.Chart) {
  const data = JSON.parse(reportPayload.textContent);
  const colors = chartColors();
  makeLineChart('reportBookingChart', data.labels, [{ label: 'Bookings', data: data.bookings }], colors);
  makeLineChart('reportRevenueChart', data.labels, [{ label: 'Net recorded revenue', data: data.revenue }], colors);
  makeBarChart('reportOccupancyChart', data.busLabels, data.busOccupancy, colors, true, '%');
}
