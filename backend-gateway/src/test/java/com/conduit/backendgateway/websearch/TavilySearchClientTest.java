package com.conduit.backendgateway.websearch;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;

class TavilySearchClientTest {

    @Test
    void keepsOnlyWebLinksDeduplicatesAndTruncatesExcerpts() throws Exception {
        var body = new ObjectMapper().readTree("""
                {"results":[
                  {"title":"A","url":"https://a.example","content":"0123456789"},
                  {"title":"A again","url":"https://a.example","content":"x"},
                  {"title":"bad","url":"javascript:alert(1)","content":"x"},
                  {"title":"B","url":"http://b.example","content":"ngan"},
                  {"title":"C","url":"https://c.example","content":"x"}]}""");

        assertThat(TavilySearchClient.parse(body, 2, 4)).containsExactly(
                new WebResult("A", "https://a.example", "0123"), new WebResult("B", "http://b.example", "ngan"));
    }

    @Test
    void withoutAKeyNothingIsSent() {
        assertThatThrownBy(() -> new TavilySearchClient(new WebSearchProperties()).search("x"))
                .isInstanceOf(WebSearchException.class)
                .hasMessageContaining("TAVILY_API_KEY");
    }
}
