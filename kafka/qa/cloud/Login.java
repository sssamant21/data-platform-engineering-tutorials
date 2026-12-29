import java.nio.file.*;
import java.util.*;
import java.io.*;
import javax.security.auth.Subject;
import javax.security.auth.callback.*;
import javax.security.auth.login.*;
import org.apache.kafka.common.security.auth.AuthenticateCallbackHandler;
import org.apache.kafka.common.security.oauthbearer.*;

// Standalone JAAS rehearsal. No broker connection or real credentials.
class Login implements AuthenticateCallbackHandler {
    record Fixture(int generation, Long startTimeMs) implements OAuthBearerToken {
        public String value() { return "fixture-" + generation; }
        public String principalName() { return "reader-mi"; }
        public Set<String> scope() { return Set.of("fixture"); }
        public long lifetimeMs() { return startTimeMs + 60000; }
    }
    int issued;
    public void configure(Map<String, ?> config, String mechanism, List<AppConfigurationEntry> entries) {}
    public void close() {}
    public void handle(Callback[] requests) throws UnsupportedCallbackException {
        for (Callback request : requests) {
            if (request instanceof OAuthBearerTokenCallback cb)
                cb.token(new Fixture(++issued, System.currentTimeMillis()));
            else throw new UnsupportedCallbackException(request);
        }
    }
    public static void main(String[] args) throws Exception {
        String text = Files.readString(Path.of(args[0])).split("```properties\\n")[1].split("```")[0];
        Properties p = new Properties();
        p.load(new StringReader(text));
        if (!p.getProperty("sasl.mechanism").equals("OAUTHBEARER") ||
            !p.getProperty("security.protocol").equals("SASL_SSL") ||
            !p.getProperty("bootstrap.servers").equals("orders-lab.servicebus.windows.net:9093"))
            throw new AssertionError("client fragment");
        Path config = Files.createTempFile("lab", ".conf");
        try {
            Files.writeString(config, "Probe { " + p.getProperty("sasl.jaas.config") + " };");
            System.setProperty("java.security.auth.login.config", "=" + config);
            Subject subject = new Subject();
            Login callback = new Login();
            for (int i = 1; i <= 2; i++) {
                LoginContext ctx = new LoginContext("Probe", subject, callback, Configuration.getConfiguration());
                ctx.login();
                var tokens = subject.getPrivateCredentials(OAuthBearerToken.class);
                if (tokens.size() != 1 || !tokens.iterator().next().value().equals("fixture-" + i))
                    throw new AssertionError("token");
                ctx.logout();
                if (!subject.getPrivateCredentials(OAuthBearerToken.class).isEmpty())
                    throw new AssertionError("stale token");
            }
            System.out.println("105 Kafka JAAS module completed two fixture logins and removed both tokens on logout");
        } finally {
            Files.deleteIfExists(config);
        }
    }
}
