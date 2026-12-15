(function () {
  "use strict";

  var SUPPORTED_EXTENSIONS = [".png", ".jpg", ".jpeg", ".bmp", ".webp"];

  var folderInput = document.getElementById("folderInput");
  var selectedInfo = document.getElementById("selectedInfo");
  var decodeBtn = document.getElementById("decodeBtn");
  var statusText = document.getElementById("statusText");
  var errorBox = document.getElementById("errorBox");
  var errorMessage = document.getElementById("errorMessage");
  var missingList = document.getElementById("missingList");
  var resultPanel = document.getElementById("resultPanel");
  var summary = document.getElementById("summary");
  var ignoredWrap = document.getElementById("ignoredWrap");
  var ignoredList = document.getElementById("ignoredList");

  var selectedFiles = [];
  var currentResultId = null;

  function extensionOf(name) {
    var idx = name.lastIndexOf(".");
    return idx >= 0 ? name.slice(idx).toLowerCase() : "";
  }

  function isSupportedImage(name) {
    return SUPPORTED_EXTENSIONS.indexOf(extensionOf(name)) >= 0;
  }

  function setStatus(text) {
    statusText.textContent = text;
  }

  function clearError() {
    errorBox.hidden = true;
    errorMessage.textContent = "";
    missingList.hidden = true;
    missingList.innerHTML = "";
  }

  function showError(error) {
    clearError();
    errorBox.hidden = false;
    var message = (error && error.message) ? error.message : "发生未知错误。";
    errorMessage.textContent = message;
    if (error && error.code === "MISSING_FRAMES" && error.details && Array.isArray(error.details.missing)) {
      error.details.missing.forEach(function (index) {
        var li = document.createElement("li");
        li.textContent = "缺失帧序号：" + index;
        missingList.appendChild(li);
      });
      missingList.hidden = error.details.missing.length === 0;
    } else if (error && error.code === "VALIDATION_ERROR" && error.details) {
      var parts = [];
      if (error.details.row !== null && error.details.row !== undefined) {
        parts.push("数据行：" + error.details.row);
      }
      if (error.details.field) {
        parts.push("字段：" + error.details.field);
      }
      if (error.details.reason) {
        parts.push("原因：" + error.details.reason);
      }
      if (parts.length) {
        var li = document.createElement("li");
        li.textContent = parts.join("；");
        missingList.appendChild(li);
        missingList.hidden = false;
      }
    }
  }

  function addSummaryRow(label, value) {
    var dt = document.createElement("dt");
    dt.textContent = label;
    var dd = document.createElement("dd");
    dd.textContent = value;
    summary.appendChild(dt);
    summary.appendChild(dd);
  }

  function renderResult(data) {
    summary.innerHTML = "";
    addSummaryRow("上传文件数", String(data.uploaded_files));
    addSummaryRow("有效帧数 / 总帧数", data.valid_frames + " / " + data.total_frames);
    addSummaryRow("去重数量", String(data.duplicate_frames));
    addSummaryRow("数据行数", String(data.rows));
    addSummaryRow("列数", String(data.columns));
    addSummaryRow("表头", data.headers.join("、"));
    addSummaryRow("工作表", data.sheet_name);
    addSummaryRow("整包校验值", data.checksum16);
    addSummaryRow("结果标识", data.result_id);

    ignoredList.innerHTML = "";
    if (!data.ignored_files || data.ignored_files.length === 0) {
      var empty = document.createElement("li");
      empty.textContent = "无";
      ignoredList.appendChild(empty);
    } else {
      data.ignored_files.forEach(function (item) {
        var li = document.createElement("li");
        li.textContent = item.filename + "：" + item.reason;
        ignoredList.appendChild(li);
      });
    }
    resultPanel.hidden = false;
  }

  folderInput.addEventListener("change", function () {
    var allFiles = Array.prototype.slice.call(folderInput.files || []);
    selectedFiles = allFiles.filter(function (file) {
      return isSupportedImage(file.name);
    });
    selectedInfo.textContent = "已选文件：" + selectedFiles.length + " 个";
    decodeBtn.disabled = selectedFiles.length === 0;
    clearError();
    setStatus("待上传");
    resultPanel.hidden = true;
    currentResultId = null;
  });

  decodeBtn.addEventListener("click", function () {
    if (selectedFiles.length === 0) {
      return;
    }
    clearError();
    resultPanel.hidden = true;
    currentResultId = null;
    decodeBtn.disabled = true;
    setStatus("识别中…");

    var formData = new FormData();
    selectedFiles.forEach(function (file) {
      formData.append("files", file, file.name);
    });

    fetch("/api/decode", { method: "POST", body: formData })
      .then(function (response) {
        return response.json().then(function (data) {
          return { ok: response.ok, data: data };
        });
      })
      .then(function (result) {
        if (!result.ok || !result.data || result.data.error) {
          showError(result.data ? result.data.error : null);
          setStatus("识别失败");
          return;
        }
        currentResultId = result.data.result_id;
        renderResult(result.data);
        setStatus("识别成功");
      })
      .catch(function () {
        showError({ message: "上传或识别请求失败，请确认服务已启动后重试。" });
        setStatus("识别失败");
      })
      .finally(function () {
        decodeBtn.disabled = selectedFiles.length === 0;
      });
  });
})();
