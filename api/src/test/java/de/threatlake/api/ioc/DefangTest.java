package de.threatlake.api.ioc;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;

class DefangTest {

    @Test
    void defangsUrlsDomainsAndIps() {
        assertThat(Defang.defang("url", "https://evil.example/path")).isEqualTo("hxxps://evil[.]example/path");
        assertThat(Defang.defang("domain", "login-paypal.example")).isEqualTo("login-paypal[.]example");
        assertThat(Defang.defang("ip:port", "203.0.113.45:443")).isEqualTo("203[.]0[.]113[.]45:443");
    }

    @Test
    void leavesHashesAlone() {
        assertThat(Defang.defang("md5_hash", "5d41402abc4b2a76b9719d911017c592"))
            .isEqualTo("5d41402abc4b2a76b9719d911017c592");
    }

    @Test
    void refangsUserInput() {
        assertThat(Defang.refang(" hxxps://evil[.]example/x ")).isEqualTo("https://evil.example/x");
        assertThat(Defang.refang("1[.]2[.]3[.]4")).isEqualTo("1.2.3.4");
        assertThat(Defang.refang(null)).isNull();
    }
}
