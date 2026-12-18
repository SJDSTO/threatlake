package de.threatlake.api;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;

@SpringBootApplication
@ConfigurationPropertiesScan
public class ThreatlakeApiApplication {

    public static void main(String[] args) {
        SpringApplication.run(ThreatlakeApiApplication.class, args);
    }
}
