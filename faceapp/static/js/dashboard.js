document.addEventListener('DOMContentLoaded', loadStats);

async function loadStats() {
  const resp = await fetch('/api/stats/');
  const json = await resp.json();
  if (!json.status) {
    toast(json.error || '统计数据加载失败', 'error');
    return;
  }

  const data = json.data;
  document.getElementById('card-total').textContent = data.today.total;
  document.getElementById('card-success').textContent = data.today.success;
  document.getElementById('card-violations').textContent = data.today.violations;
  document.getElementById('card-terminated').textContent = data.today.terminated;
  document.getElementById('rate-tip').textContent = '通过率 ' + data.today.rate + '%';

  const pie = echarts.init(document.getElementById('pie'));
  pie.setOption({
    tooltip: {trigger: 'item'},
    legend: {
      orient: 'vertical',
      right: 8,
      top: 'middle',
      itemGap: 9,
      textStyle: {fontSize: 12}
    },
    series: [{
      type: 'pie',
      radius: ['38%', '60%'],
      center: ['38%', '50%'],
      label: {show: false},
      data: data.distribution.map(function (item) {
        return {name: item.label, value: item.count};
      })
    }]
  });

  const bar = echarts.init(document.getElementById('bar'));
  bar.setOption({
    tooltip: {trigger: 'axis'},
    grid: {left: 40, right: 20, top: 30, bottom: 30},
    xAxis: {type: 'category', data: data.week.labels},
    yAxis: {type: 'value', minInterval: 1},
    series: [{
      type: 'bar',
      data: data.week.counts,
      barWidth: 26,
      itemStyle: {color: '#0d6efd'}
    }]
  });

  const monitorPie = echarts.init(document.getElementById('monitor-pie'));
  monitorPie.setOption({
    tooltip: {trigger: 'item'},
    legend: {
      orient: 'vertical',
      right: 8,
      top: 'middle',
      itemGap: 9,
      textStyle: {fontSize: 12}
    },
    series: [{
      type: 'pie',
      radius: '58%',
      center: ['38%', '50%'],
      label: {show: false},
      data: data.monitor_distribution
        .filter(function (item) { return item.count > 0; })
        .map(function (item) {
          return {name: item.label, value: item.count};
        })
    }]
  });

  const body = document.getElementById('session-body');
  if (!data.sessions.length) {
    body.innerHTML = '<tr><td colspan="6" class="text-center text-muted py-3">暂无场次</td></tr>';
  } else {
    body.innerHTML = data.sessions.map(function (session) {
      return '<tr>' +
        '<td>' + escapeHtml(session.name) + '</td>' +
        '<td>' + escapeHtml(session.subject) + '</td>' +
        '<td>' + escapeHtml(session.room) + '</td>' +
        '<td>' + session.total + '</td>' +
        '<td class="text-success">' + session.verified + '</td>' +
        '<td class="text-danger">' + session.terminated + '</td>' +
      '</tr>';
    }).join('');
  }

  window.addEventListener('resize', function () {
    pie.resize();
    bar.resize();
    monitorPie.resize();
  });
}
