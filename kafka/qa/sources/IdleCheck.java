import org.apache.kafka.clients.consumer.ConsumerConfig;
import org.apache.kafka.clients.producer.ProducerConfig;
import java.util.*;
import java.nio.file.*;
import java.util.regex.*;
class IdleCheck {
 public static void main(String[] args) throws Exception {
    String text = Files.readString(Path.of(args[0]));
    var pattern = Pattern.compile("`(metadata\\.max\\.age\\.ms|connections\\.max\\.idle\\.ms)=(\\d+)`");
    var m = pattern.matcher(text);
    var props = new HashMap<String,Object>();
    while (m.find()) {
        if (!"180000".equals(m.group(2)) || props.put(m.group(1),m.group(2)) != null) throw new AssertionError();
    }
    if (props.size()!=2) throw new AssertionError();
    for (boolean consumer : List.of(true,false)) {
        var values = new HashMap<>(props);
        String suffix = consumer ? "deserializer" : "serializer";
        String cls = "org.apache.kafka.common.serialization.String"+(consumer?"Deserializer":"Serializer");
        for(String key : List.of("key.", "value.")) values.put(key+suffix,cls);
        var config = consumer ? ConsumerConfig.configDef() : ProducerConfig.configDef();
        var result = config.parse(values);
        for (String key : props.keySet()) if (!Long.valueOf(180000L).equals(result.get(key))) throw new AssertionError(key);
    }
    System.out.println("106 Kafka 4.1.2 producer and consumer parsed both 180000 ms values");
 }
}
