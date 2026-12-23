const app = getApp();

Page({
  data: {
    dashboard: {}
  },

  onLoad() {
    this.fetchDashboard();
  },

  onPullDownRefresh() {
    this.fetchDashboard(() => wx.stopPullDownRefresh());
  },

  fetchDashboard(done) {
    const base = app.globalData.apiBaseUrl;
    const apiKey = app.globalData.apiKey;
    wx.request({
      url: `${base}/api/miniprogram/dashboard`,
      method: "GET",
      header: apiKey ? { "X-API-Key": apiKey } : {},
      success: (res) => {
        if (res.statusCode === 200) {
          this.setData({ dashboard: res.data });
        } else {
          wx.showToast({ title: `接口异常(${res.statusCode})`, icon: "none" });
        }
      },
      fail: () => {
        wx.showToast({ title: "请确认桌面程序已启动且地址正确", icon: "none" });
      },
      complete: () => {
        if (done) done();
      }
    });
  }
});
