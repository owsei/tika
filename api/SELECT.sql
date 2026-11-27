SELECT
    id,
    filename,
    content_type,
    file_size,
    created_at,
    CASE
        WHEN 'co' IS NULL THEN 0
        ELSE ts_rank(
            search_vector,
            plainto_tsquery('spanish', 'co')
        )
    END AS relevance
FROM documents
WHERE
    ('co' IS NULL OR
        search_vector @@ plainto_tsquery('spanish', 'co'))
AND
    (NULL IS NULL OR filename ILIKE NULL)
AND
    (NULL IS NULL OR content_type ILIKE NULL)
ORDER BY relevance DESC, created_at DESC
LIMIT 20 OFFSET 0;