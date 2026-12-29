import java.util.HashMap;
import org.apache.kafka.clients.producer.ProducerConfig;
import org.apache.kafka.common.config.ConfigException;
import org.apache.kafka.common.serialization.StringSerializer;

// Offline cross-check of retry-traces.py using the Kafka 4.1.2 client configuration.
class ProducerMatrix {
    public static void main(String[] args) {
        int cases = 0, rejected = 0, enabled = 0;
        for (String mode : new String[]{"default", "on", "off"})
        for (String ack : new String[]{"all", "-1", "0", "1"})
        for (int retry : new int[]{0, 1, 3, Integer.MAX_VALUE})
        for (int limit : new int[]{1, 2, 5, 6, Integer.MAX_VALUE}) {
            var p = new HashMap<String, Object>();
            p.put("bootstrap.servers", "localhost:9092");
            p.put("key.serializer", StringSerializer.class);
            p.put("value.serializer", StringSerializer.class);
            p.put("acks", ack);
            p.put("retries", retry);
            p.put("max.in.flight.requests.per.connection", limit);
            if (!mode.equals("default")) p.put("enable.idempotence", mode.equals("on"));
            boolean compatible = (ack.equals("all") || ack.equals("-1")) && retry > 0 && limit <= 5;
            boolean reject = mode.equals("on") && !compatible || mode.equals("default") && limit > 5;
            cases++;
            try {
                boolean actual = new ProducerConfig(p).getBoolean("enable.idempotence");
                if (reject || actual != (compatible && !mode.equals("off"))) throw new AssertionError(p);
                if (actual) enabled++;
            } catch (ConfigException e) {
                if (!reject) throw e;
                rejected++;
            }
        }
        System.out.printf("%d cases, %d rejected, %d enabled, %d disabled%n",
                cases, rejected, enabled, cases - rejected - enabled);
    }
}
