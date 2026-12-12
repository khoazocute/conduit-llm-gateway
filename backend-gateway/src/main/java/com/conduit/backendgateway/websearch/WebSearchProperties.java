package com.conduit.backendgateway.websearch;

import lombok.Getter;
import lombok.Setter;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

@Component
@ConfigurationProperties(prefix = "app.web-search")
@Getter
@Setter
public class WebSearchProperties {
    private String apiUrl = "https://api.tavily.com/search";
    private String apiKey = "";
    private int maxResults = 5;
    /** Cat moi doan trich: day la phan quyet dinh so token vao (va credit) cua mot luot tim. */
    private int maxCharsPerResult = 800;
    /** Phi mot luot tim (Tavily tra theo luong dung), chi ghi vao usage_logs.cost_upstream. */
    private double feeUsd = 0.008;
    /** So du toi thieu truoc khi goi. */
    private long minBalance = 5000;
}
