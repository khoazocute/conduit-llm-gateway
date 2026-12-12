package com.conduit.backendgateway.websearch;

import java.util.List;

/**
 * H5: adapter tim web. Business logic chi biet interface nay; doi nha cung cap tim kiem = them mot cai dat
 * (cung tinh than lop adapter goi model, CLAUDE.md muc 5).
 */
public interface WebSearchClient {

    /** Toi da maxResults ket qua co link http(s); nem WebSearchException khi khong goi duoc. */
    List<WebResult> search(String query);
}
