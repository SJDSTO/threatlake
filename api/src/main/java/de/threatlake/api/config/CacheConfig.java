package de.threatlake.api.config;

import org.springframework.cache.annotation.EnableCaching;
import org.springframework.context.annotation.Configuration;

/** Trino-Abfragen dauern Sekunden, aus dem Cache (Caffeine, 10 Minuten) Millisekunden. */
@Configuration
@EnableCaching
public class CacheConfig { }
