"""Language preferences and fact-preserving speech rendering.

No product/location heuristics and no translation model on financial or private
prompts. Dynamic values remain verbatim; the same underlying state/approval
checks are used regardless of spoken language.
"""
import re

MODES = ('en-IN', 'hi-IN', 'hinglish', 'auto')
ALIASES = {'english':'en-IN','अंग्रेजी':'en-IN','अंग्रेज़ी':'en-IN','इंग्लिश':'en-IN','hindi':'hi-IN','हिंदी':'hi-IN','हिन्दी':'hi-IN','हिंदी भाषा':'hi-IN','hinglish':'hinglish','हिंग्लिश':'hinglish','mix':'hinglish','both':'hinglish','a mix of both':'hinglish','hindi and english':'hinglish','hindi english mix':'hinglish','hindi and english mix':'hinglish','hindi aur english mix':'hinglish','a mix of hindi and english':'hinglish','hindi aur english':'hinglish','automatic':'auto','auto':'auto','any language':'auto','skip':'auto','कोई भी':'auto'}
ONBOARD = 'Hi, I’m Yuji. Would you prefer English, Hindi, or Hinglish? You can also just tell me what you need.'


def preference(text, onboarding=False):
    """Recognize an explicit, standalone settings command, never a task substring."""
    t=' '.join(re.sub(r'[,.!?।]+',' ',str(text).casefold()).split())
    t=re.sub(r'^(?:hey yuji|yuji|bhai|please)\s+','',t)
    t=re.sub(r'\s+(?:please|bhai|yaar)$','',t)
    if onboarding and t in ALIASES: return ALIASES[t]
    # Exact whole utterance; e.g. "find Hindi books" is not a language change.
    for pattern in (r'(?:speak|talk|respond|reply|answer|communicate) (?:to me )?in (.+)',r'(?:switch|change|set)(?: the| my)? (?:language )?(?:to )?(.+)',r'(?:i prefer|i want to speak|i want to use|let us speak|let’s speak)(?: speaking| talking)?(?: in)? (.+)',r'(.+?) (?:mein|me|में) (?:baat karo|baat kijiye|bolo|boliye|बात करो|बात कीजिए|बोलो|बोलिए)',r'(.+?) (?:mein|me|में)'):
        m=re.fullmatch(pattern,t)
        if m and m.group(1) in ALIASES: return ALIASES[m.group(1)]
    return None


def turn_mode(preferred, text, previous='en-IN'):
    if preferred in MODES[:-1]: return preferred
    # Script is sufficient evidence for a provisional Hindi voice before the LLM
    # returns. Romanized code-mixing is classified by Groq, not keyword rules.
    if re.search(r'[\u0900-\u097f]',text): return 'hi-IN'
    return previous if previous in MODES[:-1] else 'en-IN'


def locale(mode): return 'hi-IN' if mode in ('hi-IN','hinglish') else 'en-IN'


def fallback_ack(mode):
    return {'hi-IN':'ज़रूर, मैं देखती हूँ। एक पल दीजिए।','hinglish':'Bilkul, main check karti hoon. Ek minute dijiye.'}.get(mode,'I’m on it. Please give me a moment.')


def greeting(mode):
    return {'hi-IN':'नमस्ते! बताइए, मैं आपकी क्या मदद कर सकती हूँ?', 'hinglish':'Hi! Bataiye, aaj main aapki kya help kar sakti hoon?'}.get(mode,'What can I help you with?')


def changed(mode):
    return {'hi-IN':'ठीक है, अब मैं आपसे हिंदी में बात करूँगी।','hinglish':'Bilkul, ab hum Hinglish mein baat karenge.','auto':'I’ll follow the language you use as we talk.'}.get(mode,'Sure, I’ll speak in English from now on.')

# Stable workflow messages are localized without reinterpreting provider facts.
# Hindi and Hinglish variants intentionally retain familiar service terminology.
PHRASES={
 'Where should I deliver your groceries? Say your area and city, or PIN code.':('सामान कहाँ पहुँचाना है? अपना इलाका और शहर, या पिन कोड बताइए।','Groceries kahan deliver karni hain? Area aur city, ya PIN code bataiye.'),
 'Which area and city should I use for your order?':('ऑर्डर के लिए कौन सा इलाका और शहर चुनूँ?','Order ke liye kaunsa area aur city use karun?'),
 'Which delivery area should I use?':('डिलीवरी के लिए कौन सा इलाका चुनूँ?','Delivery ke liye kaunsa area use karun?'),
 'Where should I deliver your groceries instead?':('सामान किस दूसरे इलाके में पहुँचाना है?','Groceries ab kahan deliver karni hain?'),
 'I’ll look for your items now. This may take a moment.':('मैं अब आपका सामान ढूँढती हूँ। थोड़ा समय लग सकता है।','Main ab aapke items dhoondhti hoon. Thoda time lag sakta hai.'),
 'I’ve requested the verification code.':('मैंने वेरिफिकेशन कोड मँगवा दिया है।','Maine verification code request kar diya hai.'),
 'I’ll check your sign-in and continue with your order.':('मैं लॉगिन की पुष्टि करके आपका ऑर्डर आगे बढ़ाऊँगी।','Main login verify karke aapka order aage badhaungi.'),
 'I couldn’t confirm sign-in yet. Your cart is saved.':('अभी लॉगिन की पुष्टि नहीं हुई। आपका कार्ट सुरक्षित है।','Abhi login confirm nahi hua. Aapka cart saved hai.'),
 'Blinkit hasn’t accepted the code yet.':('Blinkit ने अभी कोड स्वीकार नहीं किया है।','Blinkit ne abhi code accept nahi kiya hai.'),
 'I couldn’t capture all ten digits. Your cart is saved.':('सभी दस अंक सुनाई नहीं दिए। आपका कार्ट सुरक्षित है।','Saare ten digits sunai nahi diye. Aapka cart saved hai.'),
 'I couldn’t capture all four digits. Your cart is saved.':('सभी चार अंक सुनाई नहीं दिए। आपका कार्ट सुरक्षित है।','Saare four digits sunai nahi diye. Aapka cart saved hai.'),
 'Please speak the digits again.':('कृपया अंग्रेज़ी में अंक दोबारा बोलिए।','Please English mein digits dobara boliye.'),
 'I couldn’t hear the digits. Please say them again, one at a time.':('अंक साफ़ सुनाई नहीं दिए। अंग्रेज़ी में एक-एक अंक फिर बोलिए।','Digits clear nahi sunai diye. English mein ek-ek digit phir boliye.'),
 'I didn’t hear that clearly.':('मुझे साफ़ सुनाई नहीं दिया।','Mujhe clear sunai nahi diya.'),
 'I’m having trouble hearing you. Try again in a moment.':('आपकी आवाज़ ठीक से सुनाई नहीं दे रही। थोड़ा रुककर फिर बोलिए।','Aapki awaaz clear nahi aa rahi. Ek pal baad phir boliye.'),
 'Please speak again.':('कृपया फिर बोलिए।','Please phir boliye.'),
 'Which option number?':('कौन सा विकल्प नंबर?','Kaunsa option number?'),
 'Which option?':('कौन सा विकल्प?','Kaunsa option?'),
 'Which option? Say more for other options.':('कौन सा विकल्प? दूसरे विकल्पों के लिए और बोलिए।','Kaunsa option? Aur options ke liye aur boliye.'),
 'Please tell me the full five-digit train number, or the train name.':('ट्रेन का पूरा पाँच अंकों का नंबर या नाम बताइए।','Train ka poora five-digit number ya naam bataiye.'),
 'Which train name or five digit number?':('ट्रेन का नाम या पाँच अंकों का नंबर बताइए।','Train ka naam ya five-digit number bataiye.'),
 'Which city or station are you going to?':('आप किस शहर या स्टेशन जा रहे हैं?','Aap kis city ya station ja rahe hain?'),
 'Which station or city are you leaving from?':('आप किस स्टेशन या शहर से निकलेंगे?','Aap kis station ya city se niklenge?'),
 'Which station or train?':('कौन सा स्टेशन या ट्रेन?','Kaunsa station ya train?'),
 'Where are you going?':('आपको कहाँ जाना है?','Aapko kahan jaana hai?'),
 'You can ask for more trains whenever you like.':('और ट्रेनें जानने के लिए कह सकते हैं।','Aur trains chahiye toh bataiye.'),
 'Ask for more stops if you need them.':('और स्टॉप जानने हों तो बताइए।','Aur stops chahiye toh bataiye.'),
 'I don’t have any more saved results for that search.':('उस खोज के और नतीजे मेरे पास नहीं हैं।','Us search ke aur saved results nahi hain.'),
 'There is no unfinished shopping request.':('कोई अधूरा शॉपिंग अनुरोध नहीं है।','Koi unfinished shopping request nahi hai.'),
 'Could you say that another way?':('क्या आप इसे किसी और तरह बता सकते हैं?','Kya aap ise doosre tareeke se bata sakte hain?'),
 'I’m getting your UPI payment ready.':('मैं आपका UPI भुगतान तैयार कर रही हूँ।','Main aapki UPI payment ready kar rahi hoon.'),
 'Payment link ready. Payment is not yet confirmed.':('भुगतान लिंक तैयार है। भुगतान की पुष्टि अभी नहीं हुई है।','Payment link ready hai. Payment abhi confirm nahi hui hai.'),
 'Your cart is ready. This is a test, so I haven’t requested payment.':('आपका कार्ट तैयार है। यह एक परीक्षण है, इसलिए मैंने भुगतान शुरू नहीं किया।','Aapka cart ready hai. Ye test hai, isliye payment request nahi ki hai.'),
 'The delivery address or charges changed. I haven’t requested payment.':('डिलीवरी पता या शुल्क बदल गया है। मैंने भुगतान शुरू नहीं किया।','Delivery address ya charges badal gaye hain. Payment request nahi ki hai.'),
 'Blinkit shows the store is currently closed for this area. No order started.':('Blinkit के अनुसार इस इलाके में स्टोर बंद है। ऑर्डर शुरू नहीं हुआ।','Blinkit par is area ka store band hai. Order start nahi hua.'),
 'I couldn’t confirm your delivery area on Blinkit. I’ve kept your shopping request. Say your area again or ask me to continue.':('Blinkit पर इलाका पक्का नहीं हुआ। आपका शॉपिंग अनुरोध सुरक्षित है। इलाका फिर बताइए या आगे बढ़ने को कहिए।','Blinkit par delivery area confirm nahi hua. Shopping request saved hai. Area phir bataiye ya continue karne ko kahiye.'),
 'I couldn’t finish signing in to Blinkit. No payment was initiated by this step.':('Blinkit पर लॉगिन पूरा नहीं हुआ। इस चरण में भुगतान शुरू नहीं किया गया।','Blinkit login poora nahi hua. Is step mein payment start nahi ki gayi.'),
 'I couldn’t confirm the delivery address. I won’t proceed to payment.':('डिलीवरी पता पक्का नहीं हुआ। मैं भुगतान तक नहीं जाऊँगी।','Delivery address confirm nahi hua. Main payment par nahi jaungi.'),
 'I couldn’t confirm the final bill. I won’t proceed to payment.':('अंतिम बिल पक्का नहीं हुआ। मैं भुगतान तक नहीं जाऊँगी।','Final bill confirm nahi hua. Main payment par nahi jaungi.'),
 'I couldn’t confirm the payment step. Please check the existing payment or order before trying again.':('भुगतान की स्थिति पक्की नहीं हुई। फिर कोशिश करने से पहले मौजूदा भुगतान या ऑर्डर जाँचिए।','Payment step confirm nahi hua. Dobara try karne se pehle existing payment ya order check kijiye.'),
 'I couldn’t verify the cart contents. I won’t proceed to checkout.':('कार्ट में सामान की पुष्टि नहीं हुई। मैं चेकआउट नहीं करूँगी।','Cart items verify nahi hue. Main checkout par nahi jaungi.'),
 'I couldn’t confirm whether the item was added. Say check my cart to hear what’s there. I won’t add anything twice.':('सामान जुड़ा या नहीं, पक्का नहीं हुआ। कार्ट जाँचने को कहिए। मैं दोबारा सामान नहीं जोड़ूँगी।','Item add hua ya nahi, confirm nahi hua. Check my cart boliye. Main duplicate add nahi karungi.'),
 'I couldn’t find a train with that number. Please check the train number.':('उस नंबर की ट्रेन नहीं मिली। ट्रेन नंबर जाँचिए।','Us number ki train nahi mili. Train number check kijiye.'),
 'The railway service doesn’t have the requested information right now. I can’t confirm a live position from it.':('रेलवे सेवा के पास अभी जानकारी नहीं है। ट्रेन की लाइव स्थिति पक्की नहीं कर सकती।','Railway service ke paas abhi information nahi hai. Live location confirm nahi kar sakti.'),
 'I didn’t hear a reply. Your unfinished request is saved. You can ask me to continue.':('जवाब नहीं सुनाई दिया। आपका अधूरा अनुरोध सुरक्षित है। आगे बढ़ने को कह सकते हैं।','Reply nahi sunai diya. Aapka unfinished request saved hai. Continue bol sakte hain.'),
 'Stopped. You can tell me what you need next.':('रुक गई हूँ। बताइए अब क्या करना है।','Ruk gayi hoon. Bataiye ab kya karna hai.'),
}

PHRASES.update({
 'I can take you to the official railway page to check your ticket status.':('टिकट की स्थिति देखने के लिए मैं आपको रेलवे के आधिकारिक पेज पर ले जा सकती हूँ।','Ticket status check karne ke liye main aapko official railway page par le ja sakti hoon.'),
 'A payment was initiated in this session. Check its status before starting another order.':('इस सत्र में भुगतान शुरू किया गया था। दूसरा ऑर्डर शुरू करने से पहले उसकी स्थिति जाँचिए।','Is session mein payment start hui thi. Naya order shuru karne se pehle uska status check kijiye.'),
 'A payment may already be active. Please check its status first.':('हो सकता है कि भुगतान पहले से चालू हो। पहले उसकी स्थिति जाँचिए।','Payment pehle se active ho sakti hai. Pehle status check kijiye.'),
 'I still couldn’t identify the product. Tell me its name or brand.':('सामान पहचान नहीं पाई। उसका नाम या ब्रांड बताइए।','Product identify nahi hua. Uska naam ya brand bataiye.'),
 'I couldn’t finish selecting the delivery address. I’ll stop before payment.':('डिलीवरी पता चुनना पूरा नहीं हुआ। मैं भुगतान से पहले रुकूँगी।','Delivery address select nahi hua. Main payment se pehle rukungi.'),
 'I couldn’t confirm the total matches the charges. I haven’t requested payment.':('कुल राशि और शुल्क की पुष्टि नहीं हुई। भुगतान शुरू नहीं किया है।','Total aur charges match confirm nahi hue. Payment request nahi ki hai.'),
 'Blinkit is showing a different delivery address. I haven’t requested payment.':('Blinkit दूसरा डिलीवरी पता दिखा रहा है। मैंने भुगतान शुरू नहीं किया है।','Blinkit alag delivery address dikha raha hai. Payment request nahi ki hai.'),
 'Could not verify the delivery address on payment page. No payment initiated.':('भुगतान पेज पर डिलीवरी पता पक्का नहीं हुआ। भुगतान शुरू नहीं हुआ।','Payment page par delivery address verify nahi hua. Payment initiate nahi hui.'),
 'Payment page item count is not verified. No payment initiated.':('भुगतान पेज पर सामान की संख्या पक्की नहीं हुई। भुगतान शुरू नहीं हुआ।','Payment page par item count verify nahi hua. Payment initiate nahi hui.'),
 'UPI QR control unavailable. No payment initiated.':('UPI QR का विकल्प उपलब्ध नहीं है। भुगतान शुरू नहीं हुआ।','UPI QR option available nahi hai. Payment initiate nahi hui.'),
 'No unique QR decoded. Do not generate another request blindly.':('एक स्पष्ट QR नहीं मिला। बिना जाँच के दोबारा भुगतान अनुरोध न करें।','Ek clear QR nahi mila. Bina check kiye dobara payment request mat banaiye.'),
 'Your cart is empty or I couldn’t verify its contents.':('आपका कार्ट खाली है या उसमें मौजूद सामान की पुष्टि नहीं हुई।','Aapka cart empty hai ya main items verify nahi kar paayi.'),
 'Your cart changed since your order. Please review it before checkout.':('ऑर्डर के बाद कार्ट बदल गया है। चेकआउट से पहले इसे जाँचिए।','Order ke baad cart badal gaya hai. Checkout se pehle review kijiye.'),
 'There may be items left in your Blinkit cart. Say check my cart to hear what is there. I won’t add duplicates.':('Blinkit कार्ट में सामान हो सकता है। उसे जाँचने को कहिए। मैं दोबारा सामान नहीं जोड़ूँगी।','Blinkit cart mein pehle se items ho sakte hain. Check my cart boliye. Main duplicate add nahi karungi.'),
 'Your cart still has items. Finish or review it before changing the delivery area.':('कार्ट में अभी सामान है। इलाका बदलने से पहले उसे जाँचिए या पूरा कीजिए।','Cart mein items hain. Delivery area change karne se pehle review ya finish kijiye.'),
 'I couldn’t set the quantity safely. Your cart may contain the first pack.':('सामान की मात्रा सुरक्षित रूप से बदल नहीं पाई। कार्ट में पहला पैक हो सकता है।','Quantity safely set nahi hui. Cart mein pehla pack ho sakta hai.'),
 'I couldn’t find the verification screen. Your cart is saved.':('वेरिफिकेशन स्क्रीन नहीं मिली। कार्ट सुरक्षित है।','Verification screen nahi mili. Cart saved hai.'),
 'Your cart is ready, but Blinkit needs a complete delivery address. Adding a new full delivery address by voice isn’t supported yet. I’ll keep your cart ready.':('कार्ट तैयार है, लेकिन Blinkit को पूरा पता चाहिए। आवाज़ से नया पूरा पता जोड़ने की सुविधा अभी नहीं है। कार्ट तैयार रखूँगी।','Cart ready hai, lekin Blinkit ko complete address chahiye. Voice se naya full address add karna abhi supported nahi hai. Cart ready rakhungi.'),
 'I’ll keep your cart ready until we have the right delivery address.':('सही पता मिलने तक आपका कार्ट तैयार रखूँगी।','Sahi delivery address milne tak cart ready rakhungi.'),
 'I couldn’t verify the delivery area for this cart. I haven’t changed your items.':('इस कार्ट का डिलीवरी इलाका पक्का नहीं हुआ। मैंने सामान नहीं बदला।','Is cart ka delivery area verify nahi hua. Items change nahi kiye.'),
 'You’re signed in. Your cart is ready for checkout.':('लॉगिन हो गया है। कार्ट चेकआउट के लिए तैयार है।','Login ho gaya hai. Cart checkout ke liye ready hai.'),
 'Have you verified in Blinkit that the previous payment is resolved, with no pending charge?':('क्या आपने Blinkit में जाँच लिया है कि पिछला भुगतान निपट चुका है और कोई शुल्क लंबित नहीं है? हाँ या नहीं बोलिए।','Kya aapne Blinkit mein verify kiya hai ki previous payment resolve ho gayi hai aur koi charge pending nahi hai? Haan ya nahi boliye.'),
 'Keep these items and continue shopping?':('इन सामानों को रखकर खरीदारी आगे बढ़ाऊँ?','In items ko rakhkar shopping continue karun?'),
 'There may be items or a payment in progress. Let’s check the cart before changing delivery areas.':('कार्ट में सामान या भुगतान चालू हो सकता है। इलाका बदलने से पहले कार्ट जाँचते हैं।','Items ya payment in progress ho sakti hai. Delivery area change karne se pehle cart check karte hain.'),
 'Please ask for a train schedule, live tracking or trains between stations.':('ट्रेन का समय, लाइव स्थिति या स्टेशनों के बीच ट्रेनें पूछिए।','Train schedule, live tracking ya stations ke beech trains poochhiye.'),
 'I couldn’t get your current location. Where should I deliver your groceries?':('मौजूदा इलाका नहीं मिला। सामान कहाँ पहुँचाना है?','Current area nahi mila. Groceries kahan deliver karni hain?'),
 'I couldn’t find the verification code screen.':('वेरिफिकेशन कोड की स्क्रीन नहीं मिली।','Verification code screen nahi mili.'),
 'I couldn’t finish entering the code.':('कोड डालना पूरा नहीं हुआ।','Code enter karna poora nahi hua.'),
 'The verification screen changed. I’ll stop here to avoid submitting twice.':('वेरिफिकेशन स्क्रीन बदल गई। दोबारा कोड भेजने से बचने के लिए रुकूँगी।','Verification screen change ho gayi. Double submit se bachne ke liye rukungi.'),
 'I couldn’t find that area. Could you tell me a nearby landmark or the PIN code?':('वह इलाका नहीं मिला। पास की कोई पहचान वाली जगह या पिन कोड बताइए।','Woh area nahi mila. Nearby landmark ya PIN code bataiye.'),
 'Please say all six PIN code digits, one at a time, or tell me your area and city.':('पिन कोड के सभी छह अंक एक-एक करके बोलिए, या इलाका और शहर बताइए।','PIN code ke six digits ek-ek karke boliye, ya area aur city bataiye.'),
 'Which area or PIN code should I use instead?':('कौन सा दूसरा इलाका या पिन कोड इस्तेमाल करूँ?','Kaunsa doosra area ya PIN code use karun?'),
 'I couldn’t understand that request properly. Could you say it another way?':('अनुरोध ठीक से समझ नहीं पाई। किसी और तरह से बताएँगे?','Request theek se samajh nahi aayi. Doosre tareeke se bataiye.'),
 'I couldn’t get the railway information just now. You can ask me again in a moment.':('अभी रेलवे की जानकारी नहीं मिली। थोड़ा रुककर फिर पूछ सकते हैं।','Railway information abhi nahi mili. Ek pal baad phir poochh sakte hain.'),
 'I couldn’t find the ride details just now. Please try again in a moment.':('अभी राइड की जानकारी नहीं मिली। थोड़ा रुककर फिर कोशिश करें।','Ride details abhi nahi mili. Ek pal baad phir try kijiye.'),
 'I couldn’t open Blinkit. Nothing was added or charged.':('Blinkit नहीं खुला। कुछ जोड़ा नहीं गया और कोई शुल्क नहीं लगा।','Blinkit open nahi hua. Kuch add ya charge nahi hua.'),
 'I couldn’t work out your shopping list. Please tell me the items again.':('खरीदारी की सूची समझ नहीं पाई। सामान फिर बताइए।','Shopping list samajh nahi aayi. Items phir bataiye.'),
 'I couldn’t get reliable product results from Blinkit. I haven’t retried any cart additions.':('Blinkit पर भरोसेमंद नतीजे नहीं मिले। सामान जोड़ने की दोबारा कोशिश नहीं की है।','Blinkit par reliable results nahi mile. Cart addition retry nahi kiya hai.'),
 'I couldn’t find a product that reliably matches your request.':('आपके अनुरोध से मेल खाने वाला सामान पक्का नहीं मिला।','Aapki request se matching product confirm nahi mila.'),
 'I couldn’t verify the quantity. I won’t change it again without checking the cart.':('मात्रा की पुष्टि नहीं हुई। कार्ट जाँचे बिना इसे फिर नहीं बदलूँगी।','Quantity verify nahi hui. Cart check kiye bina dobara change nahi karungi.'),
 'I couldn’t check the current order or cart status.':('अभी ऑर्डर या कार्ट की स्थिति नहीं जाँच पाई।','Current order ya cart status check nahi kar paayi.'),
 'The railway data service has reached its usage limit. I can’t retrieve a fresh update right now.':('रेलवे डेटा सेवा की उपयोग सीमा पूरी हो गई है। अभी नया अपडेट नहीं मिल सकता।','Railway data service ki usage limit poori ho gayi hai. Abhi fresh update nahi mil sakta.'),
 'My railway data allowance for this month has run out. You can still check the train on the official railway enquiry site.':('इस महीने की रेलवे डेटा सीमा खत्म हो गई है। आधिकारिक रेलवे वेबसाइट पर ट्रेन की स्थिति देख सकते हैं।','Is month ki railway data limit khatam ho gayi hai. Official railway enquiry site par train check kar sakte hain.'),
 'The railway service has a temporary request limit. Please try again in a minute.':('रेलवे सेवा की अस्थायी अनुरोध सीमा पूरी हुई है। एक मिनट बाद फिर कोशिश करें।','Railway service ki temporary request limit poori hui hai. Ek minute baad try kijiye.'),
 'I can’t access the railway data service with the current account. You can still check the official railway enquiry site.':('इस खाते से रेलवे डेटा सेवा उपलब्ध नहीं है। आधिकारिक रेलवे वेबसाइट पर जाँच सकते हैं।','Current account se railway data service access nahi ho rahi. Official enquiry site par check kar sakte hain.'),
 'The railway service says there is no running service for the requested journey date. I can’t confirm a current position.':('रेलवे सेवा के अनुसार बताई गई तारीख पर ट्रेन नहीं चल रही है। मौजूदा स्थिति पक्की नहीं कर सकती।','Railway service ke hisaab se requested date par train nahi chal rahi. Current position confirm nahi kar sakti.'),
 'The railway service couldn’t accept that request. I don’t have a verified result.':('रेलवे सेवा ने अनुरोध स्वीकार नहीं किया। पक्की जानकारी नहीं है।','Railway service ne request accept nahi ki. Verified result nahi hai.'),
 'The railway data service isn’t responding properly right now. I couldn’t get a verified update.':('रेलवे डेटा सेवा अभी ठीक से जवाब नहीं दे रही। पक्का अपडेट नहीं मिला।','Railway data service abhi theek se respond nahi kar rahi. Verified update nahi mila.'),
 'Speech recognition needs to be configured. Please ask the administrator to check the settings.':('आवाज़ पहचानने की सेवा सेट करनी होगी। व्यवस्थापक से सेटिंग जाँचने को कहिए।','Speech recognition configure karni hogi. Administrator se settings check karne ko kahiye.'),
 'Stopped. An item or payment may already have gone through. Let’s check before trying again.':('रुक गई हूँ। सामान जुड़ चुका हो सकता है या भुगतान शुरू हुआ हो सकता है। फिर कोशिश करने से पहले जाँचते हैं।','Ruk gayi hoon. Item add ya payment start ho chuki ho sakti hai. Dobara try karne se pehle check karte hain.'),
})

# Full-match patterns keep all inserted data unchanged. No generative rewrite of
# a financial confirmation, address, train number, delay or quantity.
PATTERNS=[
 (r'I couldn’t find (.+) right now\. You can tell me a different brand or flavour\.',r'अभी \1 नहीं मिला। कोई दूसरा ब्रांड या स्वाद बता सकते हैं।',r'Abhi \1 nahi mila. Koi doosra brand ya flavour bata sakte hain.'),
 (r'Great, I’ll use (.+)\.',r'ठीक है, मैं \1 इस्तेमाल करूँगी।',r'Theek hai, main \1 use karungi.'),
 (r'I’ve added (\d+) (.+), (.+), to your cart\.',r'आपके कार्ट में \1 \2, \3, जोड़ दिया है।',r'Aapke cart mein \1 \2, \3, add kar diya hai.'),
 (r'(.+) is already in your cart\. I haven’t added it twice\.',r'\1 पहले से आपके कार्ट में है। मैंने दोबारा नहीं जोड़ा।',r'\1 pehle se cart mein hai. Maine duplicate add nahi kiya.'),
 (r'Your order is (.+)\. (Delivering to .+)\. The total including charges is ([\d.]+) rupees\. Shall I get the payment ready\?',r'आपका ऑर्डर: \1। डिलीवरी पता: \2। सभी शुल्क मिलाकर कुल \3 रुपये हैं। क्या भुगतान तैयार कर दूँ? हाँ या नहीं बोलिए।',r'Aapka order: \1. Delivery address: \2. Saare charges mila kar total \3 rupees hai. Payment ready kar doon? Haan ya nahi boliye.'),
 (r'Payment request shows payee (.+) and ([\d.]+) rupees\. Verify both in your trusted UPI app\. Never speak your PIN\.',r'भुगतान में प्राप्तकर्ता \1 और राशि \2 रुपये दिख रहे हैं। अपने भरोसेमंद UPI ऐप में दोनों जाँचिए। अपना PIN कभी मत बोलिए।',r'Payment mein payee \1 aur amount \2 rupees dikh rahe hain. Trusted UPI app mein dono verify kijiye. Apna PIN kabhi mat boliye.'),
 (r'Your cart contains (.+)\. I haven’t changed anything\.',r'आपके कार्ट में \1 है। मैंने कुछ नहीं बदला।',r'Aapke cart mein \1 hai. Maine kuch change nahi kiya.'),
 (r'Option (\d+): (.+)',r'विकल्प \1: \2',r'Option \1: \2'),
 (r'Please say an option number from (\d+) to (\d+)\.',r'\1 से \2 तक कोई विकल्प नंबर बोलिए।',r'\1 se \2 tak option number boliye.'),
 (r'I found (\d+) matching trains for (.+)\. I can show the schedule, but I can’t check available seats yet\.',r'\2 के लिए \1 ट्रेनें मिलीं। समय बता सकती हूँ, सीट उपलब्धता अभी नहीं देख सकती।',r'\2 ke liye \1 trains mili hain. Schedule bata sakti hoon, seats availability abhi check nahi kar sakti.'),
 (r'(.+), train (\d+), leaves at (.+) and arrives at (.+)\.',r'\1, ट्रेन \2, \3 पर निकलती है और \4 पर पहुँचती है।',r'\1, train \2, \3 par nikalti hai aur \4 par pahunchti hai.'),
 (r'(.+) has (\d+) scheduled stops\. Here are the first five\.',r'\1 के \2 निर्धारित स्टॉप हैं। पहले पाँच बता रही हूँ।',r'\1 ke \2 scheduled stops hain. Pehle five bata rahi hoon.'),
 (r'(.+), arrival at (.+), departure at (.+)\.?',r'\1, आगमन \2, प्रस्थान \3',r'\1, arrival \2, departure \3'),
 (r'(.+), departure at (.+)',r'\1, प्रस्थान \2',r'\1, departure \2'),
 (r'I found (\d+) matches\.',r'\1 नतीजे मिले।',r'\1 matches mile.'),
 (r'Your ride to (.+) is ready to review in Uber, from (.+)\. Check the pickup, fare and confirm there\.',r'\2 से \1 तक की राइड Uber में जाँचने के लिए तैयार है। पिकअप और किराया वहीं जाँचकर पुष्टि करें।',r'\2 se \1 tak ride Uber mein review ke liye ready hai. Pickup aur fare wahin check karke confirm kijiye.'),
]


def render(text, mode, private=False):
    text=str(text)
    if not text or mode not in ('hi-IN','hinglish'): return text
    idx=int(mode=='hinglish')
    if private:
        # Vosk currently understands English digit words, not Hindi digit speech.
        if '10-digit mobile number' in text:
            return ('अपना 10 अंकों का मोबाइल नंबर अंग्रेज़ी में एक-एक अंक बोलिए। रद्द करने के लिए cancel बोलें।','Apna 10-digit mobile number English mein ek-ek digit boliye. Cancel karne ke liye cancel boliye.')[idx]
        if '4-digit OTP' in text:
            return ('4 अंकों का OTP अंग्रेज़ी में एक-एक अंक बोलिए। रद्द करने के लिए cancel बोलें।','4-digit OTP English mein ek-ek digit boliye. Cancel karne ke liye cancel boliye.')[idx]
    if text in PHRASES: return PHRASES[text][idx]
    for pattern,hi,mixed in PATTERNS:
        match=re.fullmatch(pattern,text,re.S)
        if match: return match.expand((hi,mixed)[idx])
    return text
